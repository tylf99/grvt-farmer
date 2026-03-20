from unittest.mock import AsyncMock, MagicMock

import pytest

from dnaf.alerts.telegram_bot import TelegramBot
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.core.execution import ExecutionManager


@pytest.mark.asyncio
async def test_grvt_maker_close_uses_long_expiry():
    client = GRVTClient.__new__(GRVTClient)
    client.get_instrument_tick_size = AsyncMock(return_value=0.01)
    client.get_ticker = AsyncMock(return_value={"bid": 100.0, "ask": 100.5, "last_price": 100.25})
    client.place_limit_order = AsyncMock(return_value={"order_id": "g1", "client_order_id": "c1"})
    client.get_order = AsyncMock(return_value={"status": "FILLED", "filled_size": 1.0, "avg_price": 100.5})

    result = await client.close_position_smart(
        instrument_name="HYPE_USDT_Perp",
        size=1.0,
        side="SHORT",
        prefer_maker=True,
    )

    assert result["success"] is True
    client.place_limit_order.assert_awaited_once_with(
        instrument_name="HYPE_USDT_Perp",
        side="BUY",
        size="1.0",
        price="100.00",
        post_only=True,
        expiration_seconds=86430,
    )


@pytest.mark.asyncio
async def test_execute_hardened_unwind_marks_failure_on_exception():
    mgr = ExecutionManager.__new__(ExecutionManager)
    mgr.grvt = AsyncMock()
    mgr.ext = AsyncMock()
    mgr.db = AsyncMock()
    mgr.telegram = AsyncMock()
    mgr.risk = None
    mgr._log = MagicMock()

    mgr.db.log_trade = AsyncMock(return_value=42)
    mgr.grvt.close_position_smart = AsyncMock(side_effect=RuntimeError("boom"))

    positions = [{"asset": "HYPE", "dex": "GRVT", "side": "SHORT", "size": 1.0, "mark": 10.0}]

    result = await mgr.execute_hardened_unwind("HYPE", maker_mode=True, positions_data=positions)

    assert result["circuit_breaker"] is True
    mgr.db.update_trade_status.assert_any_call(
        42,
        "CIRCUIT_BREAKER",
        error_message="UNWIND_CIRCUIT_BREAKER",
        diagnostics={"legs": [{"dex": "GRVT", "success": False, "reason": "Unexpected error closing GRVT: boom"}]},
    )


@pytest.mark.asyncio
async def test_execute_bot_unwind_clears_pending_row_when_positions_remain():
    executor = MagicMock()
    executor.execute_hardened_unwind = AsyncMock(
        return_value={"trade_id": 77, "ext_id": "E1", "close_size": 1.0, "grvt_exit": 10.0, "ext_exit": 10.0}
    )
    executor.db.update_trade_status = AsyncMock()

    risk = MagicMock()
    risk.shadow.get_all_positions = AsyncMock(
        side_effect=[
            [{"asset": "HYPE", "dex": "GRVT", "side": "SHORT", "size": 1.0}],
            [{"asset": "HYPE", "dex": "GRVT", "side": "SHORT", "size": 1.0}],
        ]
    )
    risk.shadow.audit_delta_neutrality = AsyncMock()

    bot = TelegramBot(executor, risk)
    bot.send_message = AsyncMock()

    await bot.execute_bot_unwind("HYPE", maker_mode=True)

    executor.db.update_trade_status.assert_awaited_once_with(
        77,
        "CLOSE_INCOMPLETE",
        ext_order_id="E1",
        error_message="POSITIONS_STILL_VISIBLE_AFTER_UNWIND",
    )
