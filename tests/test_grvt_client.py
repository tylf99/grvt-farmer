import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

@pytest.fixture
def mock_auth():
    auth = MagicMock(spec=GRVTAuth)
    auth.get_auth_headers.return_value = {"Authorization": "Bearer test", "X-Grvt-Account-Id": "123"}
    auth.base_url = "https://edge.testnet.grvt.io"
    return auth

@pytest.mark.asyncio
async def test_get_positions(mock_auth):
    client = GRVTClient(mock_auth)
    mock_positions = [{"instrument": "BTC_USDT_PERP", "size": "1.0"}]
    
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"positions": mock_positions}
        mock_get.return_value = mock_response
        
        positions = await client.get_positions()
        assert positions == mock_positions
        mock_get.assert_called_once()

@pytest.mark.asyncio
async def test_get_balances(mock_auth):
    client = GRVTClient(mock_auth)
    mock_balances = [{"asset": "USDT", "available": "1000"}]
    
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"balances": mock_balances}
        mock_get.return_value = mock_response
        
        balances = await client.get_balances()
        assert balances == mock_balances
