from unittest.mock import AsyncMock, MagicMock, patch

import pytest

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
async def test_get_current_leverage_returns_market_value(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client.sdk_client = MagicMock()
                client.sdk_client.account.get_leverage = AsyncMock(
                    return_value=MagicMock(
                        data=[
                            MagicMock(market="XAU-USD", leverage="25"),
                            MagicMock(market="ADA-USD", leverage="10"),
                        ]
                    )
                )

                leverage = await client.get_current_leverage("XAU-USD")

                assert leverage == 25


@pytest.mark.asyncio
async def test_update_leverage_returns_payload(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client.sdk_client = MagicMock()
                client.sdk_client.account.update_leverage = AsyncMock(
                    return_value=MagicMock(
                        status="OK",
                        data=MagicMock(market="XAU-USD", leverage="25"),
                    )
                )

                payload = await client.update_leverage("XAU-USD", 25)

                assert payload["market"] == "XAU-USD"
                assert payload["leverage"] == "25"
