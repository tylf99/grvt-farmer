import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.core.execution import ExecutionManager
from dnaf.monitor.risk import RiskConsolidator
from decimal import Decimal

@pytest.fixture
def mock_auth():
    auth = MagicMock()
    auth.stark_key = "0x123"
    auth.base_url = "https://api.test.com"
    auth.api_key = "key"
    auth.api_secret = "secret"
    auth.passphrase = "pass"
    auth.vault_id = 123
    return auth

@pytest.mark.asyncio
async def test_extended_client_fresh_price_bypass(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client.sdk_client = AsyncMock()
                
                # Mock current cached market
                mock_market = MagicMock()
                mock_market.name = "BNB-USD"
                mock_market.market_stats.mark_price = 500.0
                mock_market.trading_config.price_precision = 2
                mock_market.trading_config.min_price_change = 0.01
                mock_market.trading_config.min_order_size_change = 0.001
                mock_market.trading_config.min_order_size = 0.01  # <--- Fix
                client.markets_dict = {"BNB-USD": mock_market}
                client._ensure_markets = AsyncMock()
                
                # Mock fresh market response
                fresh_market = MagicMock()
                fresh_market.name = "BNB-USD"
                fresh_market.market_stats.mark_price = 600.0
                fresh_market.trading_config = mock_market.trading_config 
                
                mock_resp = MagicMock()
                mock_resp.data = [fresh_market]
                client.sdk_client.markets_info.get_markets = AsyncMock(return_value=mock_resp)
                
                # Patch order methods
                client.place_market_order = AsyncMock(return_value={"success": True, "order_id": "123", "filled_size": 0.01})
                client.get_order = AsyncMock(return_value={"status": "FILLED", "filled_qty": 0.01})
                
                # Act
                await client.execute_market_order_smart("BNB-USD", "BUY", 0.01)
                
                # Assert: Fresh markets WERE requested directly
                client.sdk_client.markets_info.get_markets.assert_called()

@pytest.mark.asyncio
async def test_get_instrument_min_size(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                mock_market = MagicMock()
                mock_market.trading_config.min_order_size = 0.05
                client.markets_dict = {"BNB-USD": mock_market}
                client._ensure_markets = AsyncMock()
                
                val = await client.get_instrument_min_size("BNB-USD")
                assert val == 0.05

@pytest.mark.asyncio
async def test_risk_consolidator_ignores_sub_minimum():
    mock_grvt = MagicMock()
    mock_ext = AsyncMock()
    mock_db = MagicMock()
    mock_tg = MagicMock()
    consolidator = RiskConsolidator(mock_grvt, mock_ext, mock_db, mock_tg)
    consolidator.shadow.last_audit_data = {"status": "DESYNC", "positions": {"BNB-USD": {"net_delta": Decimal("0.002")}}}
    mock_ext.get_instrument_min_size = AsyncMock(return_value=0.01)
    await consolidator.auto_correct_desync()
    mock_ext.execute_market_order_smart.assert_not_called()
