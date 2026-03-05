import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.extended import ExtendedAuth

@pytest.fixture
def mock_ext_auth():
    auth = MagicMock(spec=ExtendedAuth)
    auth.get_auth_headers.return_value = {"x-api-key": "test"}
    auth.base_url = "https://api.starknet.sepolia.extended.exchange"
    return auth

@pytest.mark.asyncio
async def test_extended_get_positions(mock_ext_auth):
    client = ExtendedClient(mock_ext_auth)
    mock_positions = [{"symbol": "BTC-PERP", "size": "0.1"}]
    
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = mock_positions
        mock_get.return_value = mock_response
        
        positions = await client.get_positions()
        assert positions == mock_positions
