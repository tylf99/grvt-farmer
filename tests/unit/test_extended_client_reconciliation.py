import pytest
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

from dnaf.connectors.extended_client import ExtendedClient


@pytest.fixture
def mock_auth():
    auth = MagicMock()
    auth.stark_key = "0x123"
    auth.base_url = "https://api.test.com"
    auth.api_key = "key"
    auth.api_secret = "secret"
    auth.passphrase = "pass"
    auth.vault_id = 123
    auth.env = "mainnet"
    return auth


@pytest.mark.asyncio
async def test_reconcile_terminal_fill_uses_later_non_zero_value(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client.sdk_client = MagicMock()

                zero_status = MagicMock()
                zero_status.data = MagicMock(filled_amount_of_synthetic=0)
                filled_status = MagicMock()
                filled_status.data = MagicMock(filled_amount_of_synthetic="0.002")

                client.sdk_client.account.get_order_by_id = AsyncMock(
                    side_effect=[zero_status, filled_status]
                )

                reconciled = await client._reconcile_terminal_fill(
                    order_id="abc",
                    expected_size=Decimal("0.002"),
                    initial_filled=Decimal("0"),
                    attempts=2,
                    delay=0,
                )

                assert reconciled == Decimal("0.002")


@pytest.mark.asyncio
async def test_reconcile_terminal_fill_infers_expected_size_when_indexer_stays_zero(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client.sdk_client = MagicMock()

                zero_status = MagicMock()
                zero_status.data = MagicMock(filled_amount_of_synthetic=0)
                client.sdk_client.account.get_order_by_id = AsyncMock(
                    return_value=zero_status
                )

                reconciled = await client._reconcile_terminal_fill(
                    order_id="abc",
                    expected_size=Decimal("0.002"),
                    initial_filled=Decimal("0"),
                    attempts=3,
                    delay=0,
                )

                assert reconciled == Decimal("0.002")


@pytest.mark.asyncio
async def test_execute_market_order_smart_classifies_order_not_accepted(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)

                market = MagicMock()
                market.name = "XRP-USD"
                market.market_stats.mark_price = Decimal("1.50")
                market.trading_config.price_precision = 4
                market.trading_config.min_price_change = Decimal("0.0001")
                market.trading_config.min_order_size = Decimal("10")
                market.trading_config.min_order_size_change = Decimal("1")
                client.markets_dict = {"XRP-USD": market}
                client._ensure_markets = AsyncMock()

                fresh_market = MagicMock()
                fresh_market.name = "XRP-USD"
                fresh_market.market_stats.mark_price = Decimal("1.50")
                fresh_market.trading_config = market.trading_config

                reject_resp = MagicMock(status="ERROR", error="insufficient margin")
                client.sdk_client = MagicMock()
                client.sdk_client.markets_info.get_markets = AsyncMock(
                    return_value=MagicMock(data=[fresh_market])
                )
                client.sdk_client.place_order = AsyncMock(return_value=reject_resp)

                result = await client.execute_market_order_smart("XRP-USD", "BUY", 100)

                assert result["success"] is False
                assert result["reason"] == "ORDER_NOT_ACCEPTED"
                assert result["action"] == "CHECK_EXTENDED_API"
                assert result["last_error"] == "insufficient margin"
                assert result["diagnostics"]["accepted_orders"] == 0


@pytest.mark.asyncio
async def test_execute_market_order_smart_classifies_zero_fill_after_accept(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)

                market = MagicMock()
                market.name = "LIT-USD"
                market.market_stats.mark_price = Decimal("1.25")
                market.trading_config.price_precision = 4
                market.trading_config.min_price_change = Decimal("0.0001")
                market.trading_config.min_order_size = Decimal("10")
                market.trading_config.min_order_size_change = Decimal("1")
                client.markets_dict = {"LIT-USD": market}
                client._ensure_markets = AsyncMock()

                fresh_market = MagicMock()
                fresh_market.name = "LIT-USD"
                fresh_market.market_stats.mark_price = Decimal("1.25")
                fresh_market.trading_config = market.trading_config

                place_resp = MagicMock(status="OK", data=MagicMock(id="ext-1"))
                status_resp = MagicMock(data=MagicMock(
                    filled_amount_of_synthetic=0,
                    status="EXPIRED",
                    status_reason="expired",
                ))
                client.sdk_client = MagicMock()
                client.sdk_client.markets_info.get_markets = AsyncMock(
                    return_value=MagicMock(data=[fresh_market])
                )
                client.sdk_client.place_order = AsyncMock(return_value=place_resp)
                client.sdk_client.account.get_order_by_id = AsyncMock(return_value=status_resp)
                client.sdk_client.orders.cancel_order = AsyncMock(return_value=None)

                result = await client.execute_market_order_smart("LIT-USD", "BUY", 50)

                assert result["success"] is False
                assert result["reason"] == "ZERO_FILL_ALL_TIERS"
                assert result["action"] == "HUMAN_REQUIRED"
                assert result["diagnostics"]["accepted_orders"] > 0
