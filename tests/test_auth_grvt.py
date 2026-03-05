import pytest
from unittest.mock import AsyncMock, patch
from dnaf.auth.grvt import GRVTAuth

@pytest.mark.asyncio
async def test_grvt_auth_login_success():
    # Mock data
    api_key = "test_api_key"
    priv_key = "0x" + "1" * 64
    acc_id = "test_acc_id"
    mock_token = "mock_session_token_123"

    auth = GRVTAuth(api_key, priv_key, acc_id)

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        from unittest.mock import MagicMock
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"session_token": mock_token}
        mock_post.return_value = mock_response

        token = await auth.login()

        assert token == mock_token
        assert auth.session_token == mock_token
        
        headers = auth.get_auth_headers()
        assert headers["Authorization"] == f"Bearer {mock_token}"
        assert headers["X-Grvt-Account-Id"] == acc_id

@pytest.mark.asyncio
async def test_grvt_auth_unauthorized():
    auth = GRVTAuth("key", "0x" + "1" * 64, "acc")
    
    with pytest.raises(ValueError, match="Not authenticated"):
        auth.get_auth_headers()
