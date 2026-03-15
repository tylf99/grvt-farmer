import aiosqlite
import pytest

from dnaf.storage.db import TradeLogger


@pytest.mark.asyncio
async def test_get_all_open_trades_returns_only_latest_row_per_pair(tmp_path):
    db_path = tmp_path / "age_monitor.db"
    db = TradeLogger(db_path=str(db_path))
    await db.init_db()

    async with aiosqlite.connect(db_path) as conn:
        await conn.execute(
            """
            INSERT INTO trades (pair, grvt_order_id, ext_order_id, side, size, timestamp, status, notified_24h)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("BNB", "old", "old", "BUY", 1.0, "2026-03-13 00:00:00", "COMPLETE", 0),
        )
        await conn.execute(
            """
            INSERT INTO trades (pair, grvt_order_id, ext_order_id, side, size, timestamp, status, notified_24h)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("BNB", "new", "new", "BUY", 1.0, "2026-03-15 07:04:38", "COMPLETE", 1),
        )
        await conn.execute(
            """
            INSERT INTO trades (pair, grvt_order_id, ext_order_id, side, size, timestamp, status, notified_24h)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("XAU", "x1", "x1", "SELL", 0.1, "2026-03-15 01:00:00", "COMPLETE", 0),
        )
        await conn.commit()

    trades = await db.get_all_open_trades()
    by_pair = {trade["pair"]: trade for trade in trades}

    assert set(by_pair.keys()) == {"BNB", "XAU"}
    assert by_pair["BNB"]["grvt_order_id"] == "new"
    assert by_pair["BNB"]["notified_24h"] == 1
