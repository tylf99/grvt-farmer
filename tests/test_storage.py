import pytest
import os
import aiosqlite
import json
import sqlite3
from dnaf.storage.db import TradeLogger

@pytest.mark.asyncio
async def test_log_trade():
    test_db = "test_trades.db"
    if os.path.exists(test_db):
        os.remove(test_db)
        
    logger = TradeLogger(db_path=test_db)
    await logger.init_db()
    
    await logger.log_trade("BTC/USDT", "g1", "e1", "LONG", 0.1, 50000, 50005, 0.0, "FILLED")
    
    async with aiosqlite.connect(test_db) as db:
        async with db.execute("SELECT pair, status FROM trades") as cursor:
            row = await cursor.fetchone()
            assert row[0] == "BTC/USDT"
            assert row[1] == "FILLED"
            
    os.remove(test_db)


@pytest.mark.asyncio
async def test_log_attribution_event_round_trip():
    test_db = "test_trades_attr.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    logger = TradeLogger(db_path=test_db)
    await logger.init_db()

    trade_id = await logger.log_trade("BTC", "g1", "e1", "BUY", 0.1, 50000, 50005, 0.0, "FILLED")
    payload = {
        "phase": "OPEN",
        "cross_venue": {"last_basis_bps": 12.3},
        "funding": {"net_hourly_long_grvt_short_ext": 0.0001},
    }
    await logger.log_attribution_event(
        trade_id=trade_id,
        pair="BTC",
        asset="BTC",
        event_type="PRE_OPEN_SNAPSHOT",
        venue="SYSTEM",
        metrics=payload,
    )

    rows = await logger.get_attribution_events(trade_id=trade_id, limit=5)
    assert len(rows) == 1
    assert rows[0]["pair"] == "BTC"
    assert rows[0]["event_type"] == "PRE_OPEN_SNAPSHOT"
    assert json.loads(rows[0]["metrics"]) == payload

    os.remove(test_db)


@pytest.mark.asyncio
async def test_active_trade_queries_ignore_unwind_rows(tmp_path):
    db_path = tmp_path / "age_guard.db"
    logger = TradeLogger(str(db_path))
    await logger.init_db()

    trade_id = await logger.log_trade("XRP", "g1", "e1", "SELL", 100, 1.5, 1.4, 0.0, "COMPLETE")
    unwind_id = await logger.log_trade("XRP", "pending", "pending", "UNWIND", 0.0, 0.0, 0.0, 0.0, "UNWIND_PENDING")

    trade = await logger.get_trade_by_pair("XRP")
    assert trade is not None
    assert trade["id"] == trade_id
    assert trade["side"] == "SELL"

    open_trades = await logger.get_all_open_trades()
    assert len(open_trades) == 1
    assert open_trades[0]["id"] == trade_id

    await logger.mark_24h_notified("XRP")
    refreshed_trade = await logger.get_trade_by_id(trade_id)
    refreshed_unwind = await logger.get_trade_by_id(unwind_id)
    assert refreshed_trade["notified_24h"] == 1
    assert refreshed_unwind["notified_24h"] == 0


@pytest.mark.asyncio
async def test_init_db_migrates_legacy_db_and_supports_attribution_events(tmp_path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            pair TEXT,
            grvt_order_id TEXT,
            ext_order_id TEXT,
            side TEXT,
            size REAL,
            price_grvt REAL,
            price_ext REAL,
            net_delta REAL,
            status TEXT
        )
        """
    )
    conn.commit()
    conn.close()

    logger = TradeLogger(str(db_path))
    await logger.init_db()
    trade_id = await logger.log_trade("BTC", "g1", "e1", "BUY", 1.0, 100.0, 101.0, 0.0, "FILLED")
    await logger.log_attribution_event(
        trade_id=trade_id,
        pair="BTC",
        asset="BTC",
        event_type="OPEN_TRADE_COMPLETE",
        venue="SYSTEM",
        metrics={"ok": True},
    )

    rows = await logger.get_attribution_events(trade_id=trade_id, limit=5)
    assert len(rows) == 1
    assert json.loads(rows[0]["metrics"]) == {"ok": True}


@pytest.mark.asyncio
async def test_manual_fill_claim_recovers_only_stale_orphan_claims(tmp_path):
    db_path = tmp_path / "manual_claims.db"
    logger = TradeLogger(str(db_path))
    await logger.init_db()

    claimed = await logger.claim_manual_fill_processing(
        fill_id="fill-1",
        grvt_order_id="g1",
        client_id="c1",
        stale_after_seconds=30,
    )
    assert claimed is True

    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            """
            UPDATE manual_watchdog_processed_fills
            SET updated_at = datetime('now', '-5 minutes')
            WHERE fill_id = 'fill-1'
            """
        )
        await db.commit()

    reclaimed = await logger.claim_manual_fill_processing(
        fill_id="fill-1",
        grvt_order_id="g1b",
        client_id="c1b",
        stale_after_seconds=30,
    )
    assert reclaimed is True

    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            """
            UPDATE manual_watchdog_processed_fills
            SET trade_id = 77,
                updated_at = datetime('now', '-5 minutes')
            WHERE fill_id = 'fill-1'
            """
        )
        await db.commit()

    blocked = await logger.claim_manual_fill_processing(
        fill_id="fill-1",
        grvt_order_id="g1c",
        client_id="c1c",
        stale_after_seconds=30,
    )
    assert blocked is False
