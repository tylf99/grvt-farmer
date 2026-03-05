import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

# --- TARGET LOGIC (Isolated for testing) ---
# This is the refactored logic we WANT to implement in cli_terminal.py
async def hardened_unwind_logic(app, target_asset, targets):
    app.log_msg(f"🚨 [SIM] INITIATING HARDENED UNWIND FOR: {target_asset}")
    
    # 1. Log PENDING to DB
    trade_id = await app.db.log_trade(
        pair=target_asset,
        grvt_id="PENDING",
        ext_id="PENDING",
        side="UNWIND",
        size=0.0,
        p_grvt=0.0,
        p_ext=0.0,
        delta=0.0,
        status="UNWIND_PENDING"
    )
    
    grvt_id = "none"
    ext_id = "none"
    close_size = 0.0
    
    for p in targets:
        dex = p['dex']
        size = p['size']
        side = p['side']
        asset = p['asset']
        close_size = max(close_size, size)
        
        app.log_msg(f"  > Closing {dex} {side} {size} {asset}...")
        
        max_retries = 5
        success = False
        for attempt in range(max_retries):
            try:
                res = None
                if dex == "GRVT":
                    res = await app.grvt.close_position(f"{asset}_USDT_Perp", size, side)
                    grvt_id = res.get('order_id', 'err')
                elif dex == "EXT":
                    res = await app.ext.close_position(f"{asset}-USD", size, side)
                    ext_id = res.get('order_id', 'err')
                
                app.log_msg(f"    🚀 {dex} Close Order Sent: {grvt_id if dex=='GRVT' else ext_id} (Attempt {attempt+1})")
                success = True
                break
            except Exception as e:
                app.log_msg(f"    ⚠️ {dex} Close Attempt {attempt+1} Failed: {e}")
                if attempt == max_retries - 1:
                    error_msg = f"❌ [CRITICAL] UNWIND HEDGE FAILED {dex}: {e}. POSITION IS NAKED."
                    await app.telegram.send_message(error_msg)
                else:
                    await asyncio.sleep(0.1) # Short sleep for simulation
                    
        if not success:
            app.log_msg(f"🚨 Fatal failure on {dex} leg. Stopping unwind sequence.")
            failed_id = "FAILED"
            await app.db.update_trade_status(trade_id, "UNWIND_FAILED", ext_order_id=failed_id if dex=="EXT" else grvt_id)
            return False

    # 2. Success! Update DB
    await app.db.update_trade_status(trade_id, "COMPLETE", ext_order_id=ext_id)
    await app.db.update_trade_size(trade_id, float(close_size))
    
    app.log_msg(f"✅ UNWIND SEQUENCE COMPLETE: {target_asset}")
    await app.telegram.send_message(f"✅ **MANUAL CLOSE CONFIRMED**: {target_asset} positions cleared.")
    return True

# --- TEST SUITE ---
class TestHardenedUnwind(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = MagicMock()
        self.app.log_msg = MagicMock()
        self.app.grvt = AsyncMock()
        self.app.ext = AsyncMock()
        self.app.db = AsyncMock()
        self.app.telegram = AsyncMock()
        
        # Default DB returns
        self.app.db.log_trade.return_value = 123
        self.app.db.update_trade_status = AsyncMock()
        self.app.db.update_trade_size = AsyncMock()

    async def test_successful_unwind(self):
        # Setup
        targets = [
            {'dex': 'GRVT', 'size': 1.0, 'side': 'SHORT', 'asset': 'BTC'},
            {'dex': 'EXT', 'size': 1.0, 'side': 'LONG', 'asset': 'BTC'}
        ]
        self.app.grvt.close_position.return_value = {'order_id': 'g_123'}
        self.app.ext.close_position.return_value = {'order_id': 'e_456'}
        
        # Execute
        result = await hardened_unwind_logic(self.app, "BTC", targets)
        
        # Assert
        self.assertTrue(result)
        self.app.db.log_trade.assert_called_with(pair="BTC", grvt_id="PENDING", ext_id="PENDING", side="UNWIND", size=0.0, p_grvt=0.0, p_ext=0.0, delta=0.0, status="UNWIND_PENDING")
        self.app.db.update_trade_status.assert_called_with(123, "COMPLETE", ext_order_id='e_456')
        self.app.telegram.send_message.assert_called()

    async def test_ext_hedge_failure_retry_success(self):
        # Setup: EXT fails once then succeeds
        targets = [
            {'dex': 'GRVT', 'size': 1.0, 'side': 'SHORT', 'asset': 'BTC'},
            {'dex': 'EXT', 'size': 1.0, 'side': 'LONG', 'asset': 'BTC'}
        ]
        self.app.grvt.close_position.return_value = {'order_id': 'g_123'}
        self.app.ext.close_position.side_effect = [Exception("API Timeout"), {'order_id': 'e_456'}]
        
        # Execute
        result = await hardened_unwind_logic(self.app, "BTC", targets)
        
        # Assert
        self.assertTrue(result)
        self.assertEqual(self.app.ext.close_position.call_count, 2)
        self.app.db.update_trade_status.assert_called_with(123, "COMPLETE", ext_order_id='e_456')

    async def test_ext_hedge_fatal_failure(self):
        # Setup: EXT fails all 5 times
        targets = [
            {'dex': 'GRVT', 'size': 1.0, 'side': 'SHORT', 'asset': 'BTC'},
            {'dex': 'EXT', 'size': 1.0, 'side': 'LONG', 'asset': 'BTC'}
        ]
        self.app.grvt.close_position.return_value = {'order_id': 'g_123'}
        self.app.ext.close_position.side_effect = Exception("Permanent Fail")
        
        # Execute
        result = await hardened_unwind_logic(self.app, "BTC", targets)
        
        # Assert
        self.assertFalse(result)
        self.assertEqual(self.app.ext.close_position.call_count, 5)
        self.app.db.update_trade_status.assert_called_with(123, "UNWIND_FAILED", ext_order_id='FAILED')
        # Check for CRITICAL alert
        alert_args = self.app.telegram.send_message.call_args_list[0][0][0]
        self.assertIn("CRITICAL", alert_args)
        self.assertIn("NAKED", alert_args)

if __name__ == "__main__":
    unittest.main()
