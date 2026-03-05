import pytest
from unittest.mock import AsyncMock, MagicMock
from decimal import Decimal
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient

@pytest.mark.asyncio
async def test_grvt_get_positions_parsing():
    """
    Verifies that GRVTClient.get_positions correctly calls the SDK 
    and returns a list of dictionaries with expected fields.
    """
    # Mock Auth
    mock_auth = MagicMock()
    mock_auth.account_id = "123"
    mock_auth.env = "testnet"
    mock_auth.api_key = "key"
    mock_auth.private_key = "0x" + "a" * 64 # Valid hex key
    
    with pytest.MonkeyPatch.context() as m:
        # Patch GrvtRawAsync to avoid real init logic
        m.setattr("dnaf.connectors.grvt_client.GrvtRawAsync", MagicMock())
        
        client = GRVTClient(mock_auth)
        
        # Manually attach mock raw_client because init mock replaced it?
        # Actually standard MagicMock return is a mock.
        # But we need to set the `positions_v1` method on that mock.
        
        # Mock the raw_client.positions_v1 method
        mock_response = MagicMock()
        pos1 = MagicMock()
        pos1.__dict__ = {
            'instrument': 'ETH_USDT_Perp',
            'size': '0.03', 
            'entry_price': '3120.50'
        }
        mock_response.result = [pos1]
        
        # client.raw_client is the Mock object created by GrvtRawAsync()
        client.raw_client.positions_v1 = AsyncMock(return_value=mock_response)
        
        positions = await client.get_positions()
        
        assert isinstance(positions, list)
        assert len(positions) == 1
        assert positions[0]['instrument'] == 'ETH_USDT_Perp'
        assert positions[0]['size'] == '0.03'
        assert positions[0]['entry_price'] == '3120.50'

@pytest.mark.asyncio
async def test_extended_get_positions_parsing():
    """
    Verifies that ExtendedClient.get_positions correctly unpacks the response.
    """
    mock_auth = MagicMock()
    mock_auth.stark_key = "0x" + "1" * 64 # Valid hex
    mock_auth.env = "testnet"
    mock_auth.vault_id = 123
    mock_auth.api_key = "key"
    
    # Patching
    with pytest.MonkeyPatch.context() as m:
        m.setattr("dnaf.connectors.extended_client.get_public_key", lambda x: 123)
        # Mock class constructors
        MockAccount = MagicMock()
        MockClient = MagicMock()
        m.setattr("dnaf.connectors.extended_client.StarkPerpetualAccount", MockAccount)
        m.setattr("dnaf.connectors.extended_client.PerpetualTradingClient", MockClient)
        
        client = ExtendedClient(mock_auth)
        
        # Mock get_positions response
        mock_resp = MagicMock()
        mock_pos = MagicMock()
        mock_pos.__dict__ = {
            'market': 'ETH-USD',
            'amount_of_synthetic': Decimal('0.01'),
            'side': 'SHORT',
            'open_price': Decimal('3070.00')
        }
        mock_resp.data = [mock_pos]
        
        client.sdk_client.account.get_positions = AsyncMock(return_value=mock_resp)
        
        result = await client.get_positions()
        
        assert "positions" in result
        positions = result["positions"]
        assert len(positions) == 1
        assert positions[0]['market'] == 'ETH-USD'
