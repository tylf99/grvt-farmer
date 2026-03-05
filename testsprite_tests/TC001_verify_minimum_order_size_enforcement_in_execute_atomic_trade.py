import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dnaf.core import execution
from dnaf.connectors import extended_client
from dnaf.core.execution import TradeStatus

@pytest.mark.asyncio
async def test_verify_minimum_order_size_enforcement_in_execute_atomic_trade():
    market_name = "TEST-MARKET"
    min_size = 0.5
    below_min_size = 0.3  # smaller than min_size to test TOO_SMALL branch
    above_min_size = 1.0  # larger than min_size to test normal execution

    # Mock markets_dict with trading_config.min_order_size
    fake_trading_config = MagicMock(min_order_size=min_size)
    fake_market_info = MagicMock(trading_config=fake_trading_config)
    extended_client_instance = extended_client.ExtendedClient()
    extended_client_instance.markets_dict = {market_name: fake_market_info}

    # Patch ExtendedClient.get_instrument_min_size to return true min size
    with patch.object(extended_client.ExtendedClient, "get_instrument_min_size", return_value=min_size, autospec=True):
        # Patch execute_market_order_smart to simulate order placing and returning successful filled order info
        with patch.object(execution, "execute_market_order_smart", new_callable=AsyncMock) as mock_execute_order:
            # Test case 1: hedge size below min_order_size -> should mark TOO_SMALL and NOT call execute_market_order_smart
            result = await execution.execute_atomic_trade(
                ext=extended_client_instance,
                market_name=market_name,
                h_size=below_min_size,
                # additional required args can be empty or dummy as needed
                **{}
            )
            assert result.status == TradeStatus.TOO_SMALL
            mock_execute_order.assert_not_awaited()

            # Reset mock for next test
            mock_execute_order.reset_mock()

            # Test case 2: hedge size above or equal to min_order_size -> should CALL execute_market_order_smart and return SUCCESS
            # Setup mock to simulate success order
            mock_execute_order.return_value = MagicMock(status=TradeStatus.SUCCESS)

            result2 = await execution.execute_atomic_trade(
                ext=extended_client_instance,
                market_name=market_name,
                h_size=above_min_size,
                **{}
            )
            assert result2.status == TradeStatus.SUCCESS
            mock_execute_order.assert_awaited_once()

test_verify_minimum_order_size_enforcement_in_execute_atomic_trade()