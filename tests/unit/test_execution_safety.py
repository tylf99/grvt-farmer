import pytest
from unittest.mock import AsyncMock, MagicMock
from dnaf.core.execution import ExecutionManager
from dnaf.monitor.risk import RiskConsolidator

@pytest.fixture
def mock_context():
    grvt = AsyncMock()
    ext = AsyncMock()
    db = AsyncMock()
    tel = AsyncMock()
    manager = ExecutionManager(grvt, ext, db, tel)
    risk = RiskConsolidator(grvt, ext, db, tel)
    manager.set_risk_manager(risk)
    return {
        "grvt": grvt,
        "ext": ext,
        "db": db,
        "tel": tel,
        "manager": manager,
        "risk": risk
    }

@pytest.mark.asyncio
async def test_zec_loop_break_logic(mock_context):
    """
    CRITICAL: Verify that the execution loop breaks even if hedges fail repeatedly.
    """
    m = mock_context["manager"]
    g = mock_context["grvt"]
    e = mock_context["ext"]

    # Setup standard trade parameters
    g.get_ticker.return_value = {'last_price': 100, 'bid': 99.5, 'ask': 100.5}
    g.get_instrument_precision.return_value = 0.0001
    e.get_instrument_precision.return_value = 0.1
    g.place_limit_order.return_value = {'order_id': 'o1', 'client_order_id': 'c1'}

    # Simulate fills
    # 1st call: 0.5 filled
    # 2nd call: 0.5 filled (same)
    # 3rd call: 1.0 filled (target reached)
    g.get_order.side_effect = [
        {'filled_size': 0.5, 'status': 'OPEN'},
        {'filled_size': 0.5, 'status': 'OPEN'},
        {'filled_size': 1.0, 'status': 'FILLED'}
    ]

    # Hedge failure
    e.execute_hybrid_market_order.return_value = {'success': False, 'filled_size': 0}

    # Execute trade - should NOT loop infinitely
    import asyncio
    try:
        await asyncio.wait_for(m.execute_atomic_trade("ZEC", 100, "LONG_GRVT"), timeout=5.0)
    except asyncio.TimeoutError:
        pytest.fail("Execution loop timed out (Likely infinite retry on failed hedge)")

    # Verify that the fill pointer moved forward (only one hedge call per delta)
    # We saw 0.5 filled once, the second call was also 0.5 -> no delta.
    # The third call was 1.0 -> 0.5 delta.
    # Total hedge calls expected: 2 (one for first 0.5, one for second 0.5)
    assert e.execute_hybrid_market_order.call_count == 2

@pytest.mark.asyncio
async def test_risk_settlement_synchronization(mock_context):
    """
    Verify Risk Manager does not interfere during settlement window.
    """
    r = mock_context["risk"]
    e = mock_context["ext"]

    # Trigger settlement lock
    r.notify_execution("BTC")
    
    # Mock desync
    r.shadow.last_audit_data = {
        "status": "DESYNC",
        "delta_imbalance": 1.0,
        "positions": {"BTC-USD": {"net_delta": 1.0}}
    }

    # Run auto-correct
    await r.auto_correct_desync()
    
    # Verify no action taken on EXT
    assert not e.execute_market_order_smart.called

@pytest.mark.asyncio
async def test_idempotency_lock_preclaim(mock_context):
    """
    Verify that PRECLAIM_LOCK is logged before order monitoring.
    """
    m = mock_context["manager"]
    db = mock_context["db"]
    g = mock_context["grvt"]

    g.get_ticker.return_value = {'last_price': 100, 'bid': 99, 'ask': 101}
    g.get_instrument_precision.return_value = 0.0001
    g.place_limit_order.return_value = {'order_id': 'o1', 'client_order_id': 'c1'}
    g.get_order.return_value = {'status': 'CANCELLED', 'filled_size': 0}

    await m.execute_atomic_trade("BTC", 100, "LONG_GRVT")
    
    # Check that db.log_trade was called with PRECLAIM_LOCK (positional or keyword)
    found = False
    for call in db.log_trade.call_args_list:
        if "PRECLAIM_LOCK" in str(call):
            found = True
            break
    assert found, f"PRECLAIM_LOCK not found. Calls: {db.log_trade.call_args_list}"
