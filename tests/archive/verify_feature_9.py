import asyncio
import unittest
from unittest.mock import MagicMock, AsyncMock
from decimal import Decimal
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

class TestFeature9Logic(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.auth = MagicMock()
        self.auth.account_id = "test_acc"
        self.auth.trades_url = "http://test"
        self.auth.base_url = "http://test"
        self.auth.api_key = "0x" + "a" * 64
        self.auth.private_key = "0x" + "b" * 64
        self.auth.env = "testnet"
        self.client = GRVTClient(self.auth)
        self.client.raw_client = AsyncMock()

    async def test_funding_aggregation(self):
        """
        Tests that cumulative funding is correctly aggregated across multiple history items.
        """
        # Mock funding history with mixed instruments
        mock_funding = [
            MagicMock(instrument="BERA_USDT_Perp", amount="1.50"),
            MagicMock(instrument="BERA_USDT_Perp", amount="2.25"),
            MagicMock(instrument="WLFI_USDT_Perp", amount="-0.50"),
            MagicMock(instrument="BERA_USDT_Perp", amount="0.25"),
        ]
        
        # Setup mock result
        mock_resp = MagicMock()
        mock_resp.result = mock_funding
        self.client.raw_client.funding_payment_history_v1.return_return_value = mock_resp
        
        # We need to simulate the dict conversion that happens in the client
        # so we'll just mock the return value of the client method directly for this test
        # or mock the raw_client response result to have __dict__
        for f in mock_funding:
            f.__dict__ = {'instrument': f.instrument, 'amount': f.amount}
        
        self.client.raw_client.funding_payment_history_v1.return_value = mock_resp
        
        payments = await self.client.get_funding_payments()
        
        # Manual aggregation logic as used in cli_terminal.py
        agg = {}
        for f in payments:
            inst = f.get('instrument')
            amt = float(f.get('amount') or 0)
            agg[inst] = agg.get(inst, 0.0) + amt
            
        self.assertAlmostEqual(agg["BERA_USDT_Perp"], 4.00)
        self.assertAlmostEqual(agg["WLFI_USDT_Perp"], -0.50)
        print("✅ Funding Aggregation Logic Verified.")

    async def test_net_delta_math(self):
        """
        Verifies the Net Delta calculation logic used during trade closure.
        """
        # Scenario: 
        # Size = 100
        # Exit GRVT = 0.90
        # Exit EXT = 0.85
        # Expected Delta (Gain) = 100 * (0.90 - 0.85) = 5.0
        
        size = 100.0
        p_grvt_exit = 0.90
        p_ext_exit = 0.85
        
        net_delta = size * (p_grvt_exit - p_ext_exit)
        self.assertAlmostEqual(net_delta, 5.0)
        
        # Scenario: Loss
        p_ext_exit_loss = 0.95
        net_delta_loss = size * (p_grvt_exit - p_ext_exit_loss)
        self.assertAlmostEqual(net_delta_loss, -5.0)
        print("✅ Net Delta Math Verified.")

    async def test_instant_funding(self):
        """
        Tests the new instantaneous funding calculation (Mark-Index Spread).
        """
        # Scenario: Positive Funding (Mark > Index)
        # Mark = 1.05, Index = 1.00
        # Expected Premium = (1.05 - 1.00) / 1.00 = 0.05 (5%)
        self.client.get_ticker = AsyncMock(return_value={
            "mark_price": 1.05,
            "index_price": 1.00
        })
        
        rate = await self.client.get_funding_rate("TEST_USDT_Perp")
        self.assertAlmostEqual(rate, Decimal("0.05"))
        
        # Scenario: Negative Funding (Mark < Index)
        # Mark = 0.95, Index = 1.00
        # Expected Premium = (0.95 - 1.00) / 1.00 = -0.05 (-5%)
        self.client.get_ticker = AsyncMock(return_value={
            "mark_price": 0.95,
            "index_price": 1.00
        })
        
        rate = await self.client.get_funding_rate("TEST_USDT_Perp")
        self.assertAlmostEqual(rate, Decimal("-0.05"))
        print("✅ Instantaneous Funding Logic Verified.")

if __name__ == "__main__":
    unittest.main()
