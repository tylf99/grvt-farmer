from unittest.mock import AsyncMock, MagicMock

import pytest

from dnaf.monitor.risk import RiskConsolidator


@pytest.mark.asyncio
async def test_ensure_grvt_fill_stream_subscribes_account_wide():
    rc = RiskConsolidator.__new__(RiskConsolidator)
    rc.grvt = MagicMock()
    rc.grvt.stream_manager = MagicMock()
    rc.grvt.stream_manager.start_private = AsyncMock()
    rc.grvt.stream_manager.ws_client = MagicMock()
    rc.grvt.stream_manager.ws_client.subscribe = AsyncMock()
    rc._grvt_fill_ws_subscribed = False
    rc._log = MagicMock()

    await rc._ensure_grvt_fill_stream()

    rc.grvt.stream_manager.start_private.assert_awaited_once()
    rc.grvt.stream_manager.ws_client.subscribe.assert_awaited_once()
    _, callback = rc.grvt.stream_manager.ws_client.subscribe.await_args.args[:2]
    assert callback == rc._on_grvt_fill_ws
    assert rc.grvt.stream_manager.ws_client.subscribe.await_args.kwargs["params"] == {}
    assert rc._grvt_fill_ws_subscribed is True


@pytest.mark.asyncio
async def test_grvt_fill_ws_message_uses_existing_dedupe_path():
    rc = RiskConsolidator.__new__(RiskConsolidator)
    rc._process_fill_alert = AsyncMock()

    msg = {
        "stream": "v1.fill",
        "data": {
            "trade_id": "123",
            "event_time": str(1_700_000_000_000_000_000),
            "instrument": "XAU_USDT_Perp",
            "is_buyer": True,
            "size": "0.01",
            "price": "2200.0",
        },
    }

    await rc._on_grvt_fill_ws(msg)

    rc._process_fill_alert.assert_awaited_once_with("GRVT", msg["data"])

