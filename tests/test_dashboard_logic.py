import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from dashboard import _fetch_data, _execute_trade

@pytest.mark.asyncio
async def test_fetch_data_logic():
    # Mocking all internal components
    with patch('dashboard.GRVTAuth'), \
         patch('dashboard.ExtendedAuth'), \
         patch('dashboard.GRVTClient') as MockGRVT, \
         patch('dashboard.ExtendedClient') as MockExt, \
         patch('dashboard.TradeLogger') as MockDB, \
         patch('dashboard.MarketOptimizer') as MockOpt:
        
        MockGRVT.return_value.get_account_summary = AsyncMock(return_value={"total_equity": 1000})
        MockExt.return_value.get_balances = AsyncMock(return_value={"total_equity": 500})
        MockDB.return_value.get_trades = AsyncMock(return_value=[])
        MockDB.return_value.init_db = AsyncMock()
        MockOpt.return_value.get_best_farming_pairs = AsyncMock(return_value=[
            {'symbol': 'ETH', 'grvt_instrument': 'ETH_USDT_Perp', 'ext_market': 'ETH-USD'}
        ])
        MockOpt.return_value.calculate_smart_direction = AsyncMock(return_value={'grvt': 'BUY'})
        
        data = await _fetch_data()
        
        assert data['grvt_equity'] == 1000.0
        assert data['ext_equity'] == 500.0
        assert 'ETH' in data['previews']
        assert data['previews']['ETH']['grvt'] == 'BUY'

@pytest.mark.asyncio
async def test_execute_trade_logic():
    with patch('dashboard.DeltaNeutralStrategy') as MockStrat:
        optimizer = MagicMock()
        optimizer.usd_to_size = AsyncMock(return_value=1.5)
        optimizer.grvt_client = MagicMock()
        optimizer.ext_client = MagicMock()
        db = MagicMock()
        
        MockStrat.return_value.execute_pair_trade = AsyncMock(return_value=True)
        
        success = await _execute_trade(optimizer, db, "ETH", 100, 5, "BUY")
        
        assert success == True
        optimizer.usd_to_size.assert_called_once()
        MockStrat.return_value.execute_pair_trade.assert_called_once()
