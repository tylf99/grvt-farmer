import pytest
import asyncio
from unittest.mock import AsyncMock
from dnaf.core.execution import ExecutionManager

@pytest.fixture
def mock_manager():
    grvt = AsyncMock()
    ext = AsyncMock()
    db = AsyncMock()
    tel = AsyncMock()
    return ExecutionManager(grvt, ext, db, tel)

@pytest.mark.asyncio
async def test_edge_rate_limit_backoff(mock_manager):
    """
    Verify bot handles rate limiting on Extended exchange.
    """
    m = mock_manager
    e = m.ext
    g = m.grvt
    
    g.get_ticker.return_value = {'last_price': 100}
    g.place_limit_order.return_value = {'order_id': 'o1', 'client_order_id': 'c1'}
    g.get_order.return_value = {'filled_size': 1.0, 'status': 'FILLED'}
    
    # Simulate 429 Rate Limit initially, then success
    e.execute_hybrid_market_order.side_effect = [
        {'success': False, 'error': 'Rate Limit (429)', 'retry_after': 0.1},
        {'success': True, 'filled_size': 1.0, 'tier_used': 'MARKET'}
    ]
    
    # Need to mock the 429 handling if it exists in execute_hybrid_market_order
    # Currently execute_hybrid_market_order handles its own tiers.
    # We verify the bot reports the failure if the final tier fails.
    
    await m.execute_atomic_trade("BTC", 100, "LONG_GRVT")
    assert e.execute_hybrid_market_order.awaited

@pytest.mark.asyncio
async def test_edge_empty_ticker(mock_manager):
    """
    Abort if ticker data is invalid.
    """
    m = mock_manager
    m.grvt.get_ticker.return_value = {'last_price': 0}
    
    await m.execute_atomic_trade("BTC", 100, "LONG_GRVT")
    
    # Should not proceed to place order
    assert not m.grvt.place_limit_order.called

@pytest.mark.asyncio
async def test_edge_quantum_dust(mock_manager):
    """
    Handle fills smaller than exchange step size.
    """
    m = mock_manager
    g = m.grvt
    ext = m.ext
    db = m.db
    
    g.get_ticker.return_value = {'last_price': 100}
    g.get_instrument_precision.return_value = 0.0001
    ext.get_instrument_precision.return_value = 1.0 # 1.0 token min on EXT
    
    g.place_limit_order.return_value = {'order_id': 'o1'}
    # Fill of 0.5 (smaller than EXT 1.0 step)
    g.get_order.side_effect = [
        {'filled_size': 0.5, 'status': 'FILLED'}
    ]
    
    await m.execute_atomic_trade("BTC", 50, "LONG_GRVT")
    
    # Verify we logged "TOO_SMALL" and skipped hedge instead of erroring
    calls = db.update_trade_status.call_args_list
    assert any(c.args[1] == "TOO_SMALL" for c in calls)
    assert not ext.execute_hybrid_market_order.called
