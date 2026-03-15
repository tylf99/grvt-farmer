import pytest
from unittest.mock import AsyncMock

from dnaf.core.execution import ExecutionManager


@pytest.fixture
def mock_manager():
    grvt = AsyncMock()
    ext = AsyncMock()
    db = AsyncMock()
    tel = AsyncMock()
    manager = ExecutionManager(grvt, ext, db, tel)
    return manager, grvt, ext, db, tel


@pytest.mark.asyncio
async def test_unfilled_trade_closure_sends_telegram_alert(mock_manager):
    manager, grvt, ext, db, tel = mock_manager

    grvt.get_ticker.return_value = {"last_price": 100, "bid": 99, "ask": 101}
    grvt.get_instrument_precision.return_value = 0.0001
    grvt.place_limit_order.return_value = {"order_id": "o1", "client_order_id": "c1"}
    grvt.get_order.side_effect = [
        {"filled_size": 0.0, "status": "OPEN"},
        {"filled_size": 0.0, "status": "CANCELLED"},
    ]
    grvt.stream_manager.start_private = AsyncMock()
    grvt.stream_manager.ws_client.subscribe = AsyncMock()

    ext.get_instrument_precision.return_value = 0.0001
    ext.get_instrument_min_size.return_value = 0.0001

    await manager.execute_atomic_trade("PUMP", 1000, "LONG_GRVT")

    sent_messages = [call.args[0] for call in tel.send_message.await_args_list]
    assert any("ENTRY ORDER CLOSED UNFILLED" in msg for msg in sent_messages)
    assert any("Status: CANCELLED" in msg for msg in sent_messages)
