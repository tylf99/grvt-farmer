import asyncio
import logging
import unittest
from unittest.mock import AsyncMock, MagicMock
from dnaf.alerts.telegram_bot import TelegramBot
from dnaf.core.execution import ExecutionManager

# Setup basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class TestCloseResilience(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Mock dependencies
        self.grvt = AsyncMock()
        self.ext = AsyncMock()
        self.db = AsyncMock()
        self.telegram = AsyncMock()
        self.risk = AsyncMock()
        
        # Initialize ExecutionManager
        self.executor = ExecutionManager(self.grvt, self.ext, self.db, self.telegram)
        self.executor.set_risk_manager(self.risk)
        
        # Initialize TelegramBot
        self.bot = TelegramBot(self.executor, self.risk)
        self.bot.send_message = AsyncMock()

    async def test_safe_spawn_exception_reporting(self):
        """Verify that safe_spawn catches and reports exceptions to Telegram."""
        async def failing_task():
            raise RuntimeError("Exotic Unwind Failure")

        # Spawn the task
        await self.bot.safe_spawn(failing_task(), "Failing Task Test")
        
        # Check if Telegram received the error message
        self.bot.send_message.assert_called_with(
            "🔥 **Fatal Error** during `Failing Task Test`:\n`Exotic Unwind Failure`"
        )

    async def test_multi_leg_unwind_persistence(self):
        """Verify that all legs are attempted even if one fails."""
        # Setup positions: 1 GRVT, 1 EXT
        positions = [
            {'dex': 'GRVT', 'asset': 'LTC', 'size': 10, 'side': 'LONG'},
            {'dex': 'EXT', 'asset': 'LTC', 'size': 10, 'side': 'SHORT'}
        ]
        
        # GRVT fails, EXT should still be called
        self.grvt.close_position_smart.return_value = {'success': False, 'reason': 'GRVT Hung'}
        self.ext.close_position_smart.return_value = {'success': True, 'order_id': 'ext_ok'}
        
        result = await self.executor.execute_hardened_unwind("LTC", positions_data=positions)
        
        # Assertions
        self.grvt.close_position_smart.assert_called()
        self.ext.close_position_smart.assert_called() # Should still be called despite GRVT failure
        self.assertTrue(result['circuit_breaker'])
        
        # Check that Telegram was notified about the circuit breaker but NOT a total hang
        self.telegram.send_message.assert_any_call(
            "🚨 **UNWIND INITIATED**: LTC (2 legs) | Mode: MARKET"
        )
        # Verify consolidated diagnostics
        call_args = self.telegram.send_message.call_args_list
        found_diag = False
        for call in call_args:
            if "UNWIND CIRCUIT BREAKER" in call.args[0] and "GRVT: GRVT Hung" in call.args[0]:
                found_diag = True
                break
        self.assertTrue(found_diag, "Did not find consolidated diagnostics in TG message")

if __name__ == "__main__":
    unittest.main()
