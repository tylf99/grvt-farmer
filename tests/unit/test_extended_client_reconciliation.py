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
