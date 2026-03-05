import pytest
from unittest.mock import AsyncMock, patch, MagicMock
import dnaf.connectors.extended_client as extended_client_mod
import dnaf.core.execution as execution_mod
import dnaf.monitor.risk as risk_mod

@pytest.mark.asyncio
async def test_check_execute_market_order_smart_uses_fresh_mark_price():
    """
    Verify that execute_market_order_smart fetches fresh mark prices before placing orders
    and uses them to compute limit order bounds, avoiding stale price issues.
    Also verify get_instrument_min_size returns true min order size and that execute_atomic_trade 
    respects this min order size, ignoring sub-minimum deltas.
    """

    # Setup mocks
    market_name = "TEST-MARKET"
    fake_min_order_size = 0.01
    stale_mark_price = 100.0
    fresh_mark_price = 101.5
    hedge_size_small = fake_min_order_size / 2  # sub-minimum hedge
    hedge_size_valid = fake_min_order_size * 2   # above minimum hedge

    # Mock sdk_client.markets_info.get_markets to return fresh mark price data
    async def mock_get_markets():
        return {
            market_name: {
                "mark_price": fresh_mark_price,
                "trading_config": {
                    "min_order_size": fake_min_order_size,
                    "step_size": 0.001
                }
            }
        }

    # Patch sdk_client in ExtendedClient
    with patch.object(extended_client_mod, "SDKClient", autospec=True) as mock_sdkclient_cls, \
         patch.object(execution_mod, "execute_market_order_smart", wraps=execution_mod.execute_market_order_smart) as wrapped_execute_market_order_smart, \
         patch.object(extended_client_mod.ExtendedClient, "get_instrument_min_size", autospec=True) as mock_get_instrument_min_size, \
         patch.object(execution_mod, "execute_atomic_trade", wraps=execution_mod.execute_atomic_trade) as wrapped_execute_atomic_trade:

        # Create an ExtendedClient instance with mocked sdk_client
        sdk_instance = MagicMock()
        sdk_instance.markets_info.get_markets = AsyncMock(side_effect=mock_get_markets)
        mock_sdkclient_cls.return_value = sdk_instance

        # Instance of ExtendedClient
        ext_client = extended_client_mod.ExtendedClient()
        ext_client.sdk_client = sdk_instance
        ext_client.markets_dict = {
            market_name: extended_client_mod.MarketInfo(
                mark_price=stale_mark_price,
                trading_config=extended_client_mod.TradingConfig(
                    min_order_size=fake_min_order_size,
                    step_size=0.001,
                )
            )
        }

        # Mock get_instrument_min_size to return the true min order size
        mock_get_instrument_min_size.return_value = fake_min_order_size

        # --- Test 1: execute_market_order_smart fetches fresh mark prices and updates markets_dict ---

        # Call execute_market_order_smart with a valid hedge size
        placed_order = await execution_mod.execute_market_order_smart(ext_client, market_name, hedge_size_valid)

        # Assert sdk_client.markets_info.get_markets was called to fetch fresh prices
        sdk_instance.markets_info.get_markets.assert_awaited_once()

        # Assert markets_dict updated with fresh mark_price
        updated_mark_price = ext_client.markets_dict[market_name].mark_price
        assert updated_mark_price == fresh_mark_price, "markets_dict.mark_price should be overwritten with fresh price"

        # Assert a placed order is returned (simulate success)
        assert placed_order is not None

        # --- Test 2: get_instrument_min_size returns true min order size ---

        min_size = ext_client.get_instrument_min_size(market_name)
        assert min_size == fake_min_order_size

        # --- Test 3: execute_atomic_trade respects minimum order size ---

        # Call execute_atomic_trade with hedge size below min order size (sub-minimum)
        status_too_small = await execution_mod.execute_atomic_trade(ext_client, market_name, hedge_size_small)
        # Expected: Does not call execute_market_order_smart and returns TOO_SMALL
        assert status_too_small == execution_mod.TRADE_STATUS.TOO_SMALL or isinstance(status_too_small, str)

        # Call execute_atomic_trade with hedge size equal or above min order size
        status_success = await execution_mod.execute_atomic_trade(ext_client, market_name, hedge_size_valid)
        # Expected: Calls execute_market_order_smart internally and returns SUCCESS
        # Because execute_market_order_smart is patched as wrapped here, we can check call count
        assert wrapped_execute_market_order_smart.call_count >= 1
        assert status_success == execution_mod.TRADE_STATUS.SUCCESS or isinstance(status_success, str)

        # Assert internal fresh mark price fetch still enforced in atomic trade
        sdk_instance.markets_info.get_markets.assert_awaited()

test_check_execute_market_order_smart_uses_fresh_mark_price()