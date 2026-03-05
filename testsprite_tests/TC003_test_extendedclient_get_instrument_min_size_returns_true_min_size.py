import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from connectors.extended_client import ExtendedClient
from core.execution import execute_market_order_smart, execute_atomic_trade
from monitor.risk import risk_sentinel_loop


class TestExtendedClientMinSize(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Patch the SDK client and markets_dict used in ExtendedClient
        self.patcher_sdk = patch("connectors.extended_client.sdk_client", autospec=True)
        self.mock_sdk = self.patcher_sdk.start()

        # Create an ExtendedClient instance with mocked properties
        self.ext_client = ExtendedClient()
        # Create a sample market and trading config for test
        self.market_name = "TEST-MARKET"

        class TradingConfig:
            def __init__(self, min_order_size, step_size):
                self.min_order_size = min_order_size
                self.step_size = step_size

        class MarketData:
            def __init__(self, trading_config, mark_price):
                self.trading_config = trading_config
                self.mark_price = mark_price

        self.true_min_order_size = 0.005
        self.step_size = 0.01

        self.market_data_with_min_size = MarketData(
            trading_config=TradingConfig(min_order_size=self.true_min_order_size, step_size=self.step_size),
            mark_price=100.0,
        )
        self.market_data_without_min_size = MarketData(
            trading_config=TradingConfig(min_order_size=None, step_size=self.step_size),
            mark_price=100.0,
        )

        # Setup markets_dict with min_order_size set
        self.ext_client.markets_dict = {
            self.market_name: self.market_data_with_min_size,
            "NO_MIN_MARKET": self.market_data_without_min_size,
        }

    async def asyncTearDown(self):
        self.patcher_sdk.stop()

    async def test_get_instrument_min_size_returns_true_min_size_or_step(self):
        # Case 1: Cached min_order_size is present. Should return it.
        min_size = self.ext_client.get_instrument_min_size(self.market_name)
        self.assertEqual(min_size, self.true_min_order_size)

        # Case 2: Cached min_order_size is None, should fallback to step_size.
        min_size_default = self.ext_client.get_instrument_min_size("NO_MIN_MARKET")
        self.assertEqual(min_size_default, self.step_size)

    @patch("core.execution.sdk_client", autospec=True)
    async def test_execute_market_order_smart_fetches_fresh_mark_price(self, mock_sdk_client):
        # Arrange
        fresh_mark_price = 123.45
        # Simulate sdk client's get_markets to update mark_price
        mock_sdk_client.markets_info.get_markets = AsyncMock(
            return_value={
                self.market_name: {"mark_price": fresh_mark_price}
            }
        )
        # Setup mocked markets_dict
        self.ext_client.markets_dict[self.market_name].mark_price = 100.0

        # Patch ExtendedClient to use our ext_client instance
        with patch("core.execution.ext_client", self.ext_client):
            # Act
            result = await execute_market_order_smart(
                market_name=self.market_name,
                side="buy",
                quantity=1.0,
                price=None,
                timeout=30,
            )

        # Assert fresh mark price was used to overwrite cached mark_price
        self.assertEqual(self.ext_client.markets_dict[self.market_name].mark_price, fresh_mark_price)
        self.assertTrue(result["success"])

    @patch("core.execution.ext_client", autospec=True)
    async def test_execute_atomic_trade_respects_min_order_size(self, mock_ext_client):
        # Arrange
        # mocked min_order_size
        mock_ext_client.get_instrument_min_size.return_value = 0.01
        # Patch execute_market_order_smart to track calls
        with patch("core.execution.execute_market_order_smart", autospec=True) as mock_execute_order:
            mock_execute_order.return_value = {"success": True, "filled_qty": 0.02}

            # Act 1: Hedge size above min_order_size should call execute_market_order_smart
            result_success = await execute_atomic_trade(
                maker_side="buy",
                maker_quantity=0.05,
                hedge_quantity=0.02,
                market_name=self.market_name,
            )

            # Act 2: Hedge size below min_order_size should NOT call execute_market_order_smart
            result_too_small = await execute_atomic_trade(
                maker_side="buy",
                maker_quantity=0.05,
                hedge_quantity=0.005,
                market_name=self.market_name,
            )

        # Assert execute_market_order_smart called only once for above min order size
        self.assertEqual(mock_execute_order.call_count, 1)
        self.assertEqual(result_success["status"], "SUCCESS")
        self.assertEqual(result_too_small["status"], "TOO_SMALL")

    @patch("core.execution.ext_client", autospec=True)
    @patch("core.execution.execute_atomic_trade", autospec=True)
    async def test_risk_sentinel_loop_ignores_sub_min_deltas_and_hedges_valid_deltas(self, mock_execute_atomic_trade, mock_ext_client):
        # Arrange
        true_min_size = 0.01
        mock_ext_client.get_instrument_min_size.return_value = true_min_size
        mock_execute_atomic_trade.return_value = {"status": "SUCCESS"}

        # Setup ExtendedClient in risk module
        with patch("monitor.risk.ext_client", mock_ext_client):
            # Case 1: net_delta abs < min_order_size, no hedge
            with patch("monitor.risk.compute_net_delta", return_value=0.005):
                result = await risk_sentinel_loop()
                self.assertIn("skipped hedge", result["log"].lower())
                mock_execute_atomic_trade.assert_not_called()

            # Case 2: net_delta abs >= min_order_size, hedge occurs
            with patch("monitor.risk.compute_net_delta", return_value=0.02):
                result = await risk_sentinel_loop()
                mock_execute_atomic_trade.assert_called()


def run_test():
    unittest.main(module=__name__, verbosity=2, exit=False)


run_test()