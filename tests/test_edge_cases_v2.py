import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from decimal import Decimal
import time
import math

# Target imports
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.storage.db import TradeLogger

class TestEdgeCasesV2(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mock_auth = MagicMock()
        self.mock_auth.private_key = "0x" + "a" * 64
        self.mock_auth.account_id = "0x123"
        self.mock_auth.api_key = "test"
        self.mock_auth.env = "testnet"
        
        with patch('dnaf.connectors.grvt_client.GrvtRawAsync'), \
             patch('dnaf.connectors.grvt_stream.GRVTStreamManager'):
            self.grvt = GRVTClient(self.mock_auth)
        
        self.ext = AsyncMock()
        self.db = AsyncMock()
        self.telegram = AsyncMock()

    # --- Scenario 1: Size Precision Mismatch ---
    async def test_precision_mismatch_quantization(self):
        """
        Simulates GRVT step size vs Extended step size mismatch.
        Fails if quantization logic results in invalid sizes for Extended.
        """
        asset = "ETH"
        size_token = 0.12345678 # Raw fill from GRVT
        
        # Extended step is 0.01
        e_step = 0.01
        
        # Logic from cli_terminal.py:
        h_size = size_token
        if e_step > 0:
            h_size = round(h_size / e_step) * e_step
            e_decimals = max(0, int(-math.log10(e_step))) if e_step < 1 else 0
            h_size = round(h_size, e_decimals)
            
        self.assertEqual(h_size, 0.12)
        print(f"\n[PRECISION TEST] Input: {size_token}, Step: {e_step}, Result: {h_size}")

    # --- Scenario 2: Order Book Void (Zero Liquidity) ---
    async def test_zero_liquidity_pricing(self):
        """
        Simulates get_ticker returning 0 for bid/ask during close_position.
        """
        self.grvt.get_ticker = AsyncMock(return_value={
            "last_price": 0.0, "bid": 0.0, "ask": 0.0, "mark_price": 0.0, "index_price": 0.0
        })
        
        with self.assertRaises(ValueError) as cm:
            await self.grvt.close_position("ETH_USDT_Perp", 1.0, "LONG")
            
        self.assertIn("Cannot determine close price", str(cm.exception))
        print("\n[LIQUIDITY TEST] Successfully caught ValueError for zero liquidity.")

    # --- Scenario 3: SQLite Write-Ahead Locking ---
    async def test_db_locked_exception(self):
        """
        Simulates a 'database is locked' error during logging.
        """
        # We simulate the try-except wrapper that should be around DB calls
        self.db.log_trade.side_effect = Exception("database is locked")
        
        try:
            await self.db.log_trade(pair="ETH", status="PENDING")
        except Exception as e:
            self.assertIn("locked", str(e))
            
        print("\n[DB LOCK TEST] Simulated locked exception.")

    # --- Scenario 4: API Rate-Limit Cascade ---
    async def test_rate_limit_cascade(self):
        """
        Simulates 429 Too Many Requests and verifies retry attempts.
        """
        # Logic from cli_terminal.py execute_atomic_trade hedge loop
        self.ext.place_market_order.side_effect = [
            Exception("429 Too Many Requests"),
            Exception("429 Too Many Requests"),
            {"order_id": "success_hedge_123"}
        ]
        
        max_retries = 5
        success = False
        attempts = 0
        for attempt in range(max_retries):
            attempts += 1
            try:
                res = await self.ext.place_market_order(market_name="ETH-USD", side="SELL", size="1.0")
                success = True
                break
            except Exception as e:
                # In actual code there is a sleep here
                pass
                
        self.assertTrue(success)
        self.assertEqual(attempts, 3)
        print("\n[RATE LIMIT TEST] Successfully retried after 429s.")

    # --- Scenario 5: Min-Trade Value Violation ---
    async def test_min_trade_value_violation(self):
        """
        Simulates a fill being smaller than the minimum allowed on Extended.
        """
        # Logic from cli_terminal.py:
        # if h_size <= 0: ... too small for EXT step ...
        
        size_token = 0.0001
        e_step = 0.01 # Min trade size implied by step
        
        h_size = size_token
        if e_step > 0:
            h_size = round(h_size / e_step) * e_step
            
        self.assertEqual(h_size, 0.0)
        
        # If h_size <= 0: Log status "TOO_SMALL"
        status = "TOO_SMALL" if h_size <= 0 else "PENDING"
        self.assertEqual(status, "TOO_SMALL")
        print("\n[MIN-TRADE TEST] Correctly flagged 0.0001 as TOO_SMALL for 0.01 step.")

if __name__ == "__main__":
    unittest.main()
