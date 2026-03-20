from unittest.mock import AsyncMock, MagicMock

import pytest

from dnaf.monitor.risk import RiskConsolidator


@pytest.mark.asyncio
async def test_ext_account_ws_trade_message_uses_existing_dedupe_path():
    rc = RiskConsolidator.__new__(RiskConsolidator)
    rc._ext_fill_ws_connected = False
    rc._process_fill_alert = AsyncMock()

    msg = {
        "type": "TRADE",
        "data": {
            "trades": [
                {
                    "id": 123,
                    "created_time": 1_700_000_000_000,
                    "market": "XAU-USD",
                    "side": "buy",
                    "qty": "0.01",
                    "price": "2200.0",
                }
            ]
        },
    }

    await rc._on_ext_account_ws(msg)

    rc._process_fill_alert.assert_awaited_once_with("EXT", msg["data"]["trades"][0])
    assert rc._ext_fill_ws_connected is True


@pytest.mark.asyncio
async def test_fill_monitor_skips_ext_poll_when_ws_is_connected():
    rc = RiskConsolidator.__new__(RiskConsolidator)
    rc._running = True
    rc._ext_fill_ws_connected = True
    rc.grvt = MagicMock()
    rc.ext = MagicMock()
    rc.ext.get_trades = AsyncMock()
    rc._process_fill_alert = AsyncMock()

    async def stop_after_first_sleep(_interval):
        rc._running = False

    rc.grvt.raw_client = MagicMock()
    rc.grvt.auth = MagicMock(account_id="1")
    rc.grvt.raw_client.fill_history_v1 = AsyncMock(
        return_value=MagicMock(
            result=[
                {
                    "trade_id": "123",
                    "event_time": str(1_700_000_000_000_000_000),
                    "instrument": "XAU_USDT_Perp",
                    "is_buyer": True,
                    "size": "0.01",
                    "price": "2200.0",
                }
            ]
        )
    )

    import dnaf.monitor.risk as risk_module

    original_sleep = risk_module.asyncio.sleep
    risk_module.asyncio.sleep = stop_after_first_sleep
    try:
        await rc.fill_monitor_loop(interval=30)
    finally:
        risk_module.asyncio.sleep = original_sleep

    rc.ext.get_trades.assert_not_awaited()
    rc._process_fill_alert.assert_awaited_once()
