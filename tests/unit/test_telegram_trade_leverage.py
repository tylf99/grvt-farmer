from unittest.mock import AsyncMock, MagicMock

import pytest

from dnaf.alerts.telegram_bot import TelegramBot


@pytest.mark.asyncio
async def test_execute_trade_with_leverage_updates_market_before_trade():
    executor = MagicMock()
    executor.ext.get_current_leverage = AsyncMock(return_value=10)
    executor.ext.update_leverage = AsyncMock(return_value={"market": "XAU-USD", "leverage": 25})
    executor.execute_atomic_trade = AsyncMock()

    risk = MagicMock()
    bot = TelegramBot(executor, risk)
    bot.send_message = AsyncMock()

    await bot.execute_trade_with_leverage(
        asset="XAU",
        size_usd=200.0,
        direction="SHORT_GRVT_LONG_EXT",
        leverage=25,
    )

    executor.ext.update_leverage.assert_awaited_once_with("XAU-USD", 25)
    executor.execute_atomic_trade.assert_awaited_once_with("XAU", 200.0, "SHORT_GRVT_LONG_EXT")


@pytest.mark.asyncio
async def test_execute_trade_with_leverage_skips_update_when_already_matching():
    executor = MagicMock()
    executor.ext.get_current_leverage = AsyncMock(return_value=25)
    executor.ext.update_leverage = AsyncMock()
    executor.execute_atomic_trade = AsyncMock()

    risk = MagicMock()
    bot = TelegramBot(executor, risk)
    bot.send_message = AsyncMock()

    await bot.execute_trade_with_leverage(
        asset="XAU",
        size_usd=200.0,
        direction="SHORT_GRVT_LONG_EXT",
        leverage=25,
    )

    executor.ext.update_leverage.assert_not_awaited()
    executor.execute_atomic_trade.assert_awaited_once_with("XAU", 200.0, "SHORT_GRVT_LONG_EXT")
