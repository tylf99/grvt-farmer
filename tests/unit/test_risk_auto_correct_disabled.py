import pytest
from unittest.mock import AsyncMock, MagicMock

from dnaf.monitor.risk import RiskConsolidator


@pytest.mark.asyncio
async def test_desync_alert_does_not_auto_trade_when_disabled():
    grvt = AsyncMock()
    ext = AsyncMock()
    db = AsyncMock()
    telegram = AsyncMock()

    risk = RiskConsolidator(grvt, ext, db, telegram)
    risk._running = True
    risk.shadow.last_audit_data = {
        "status": "DESYNC",
        "delta_imbalance": 10.0,
        "positions": {"PUMP-USD": {"net_delta": 10.0}},
    }

    grvt.get_account_summary.return_value = {"total_equity": 1000, "maintenance_margin": 100}

    async def stop_after_first_sleep(_):
        risk._running = False

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("dnaf.monitor.risk.asyncio.sleep", stop_after_first_sleep)
        await risk.risk_sentinel_loop(interval=5)

    ext.execute_market_order_smart.assert_not_called()
    sent_messages = [call.args[0] for call in telegram.send_message.await_args_list]
    assert any("DELTA DESYNC" in msg for msg in sent_messages)
    assert any("AUTO-CORRECT DISABLED" in msg for msg in sent_messages)
