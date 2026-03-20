import json

import pytest

from dnaf.storage.db import TradeLogger


@pytest.mark.asyncio
async def test_update_trade_status_persists_failure_reason_and_diagnostics(tmp_path):
    db_path = tmp_path / "trades.db"
    logger = TradeLogger(str(db_path))
    await logger.init_db()

    trade_id = await logger.log_trade(
        pair="XRP",
        grvt_id="g1",
        ext_id="HEDGING",
        side="SELL",
        size=100,
        p_grvt=1.5,
        p_ext=0.0,
        delta=0.0,
        status="FILLED",
        client_id="c1",
    )

    diagnostics = {
        "final_state": "CIRCUIT_BREAKER",
        "attempts": [{"tier": "MARKET", "filled": 0.0, "error": None}],
    }
    await logger.update_trade_status(
        trade_id,
        "FAILED_HEDGE",
        error_message="ALL_TIERS_EXHAUSTED",
        diagnostics=diagnostics,
    )

    rows = await logger.get_trades(limit=5)
    assert rows[0]["status"] == "FAILED_HEDGE"
    assert rows[0]["error_message"] == "ALL_TIERS_EXHAUSTED"
    assert json.loads(rows[0]["diagnostics"]) == diagnostics
