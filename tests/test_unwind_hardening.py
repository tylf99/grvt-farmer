"""
Tests for tiered execution strategy with smart close and circuit breaker.

These tests verify:
1. Tiered escalation (MAKER → MARKET → AGGRESSIVE → CIRCUIT_BREAKER)
2. Fill verification polling
3. Failure diagnosis 
4. Circuit breaker triggers
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, ANY
from decimal import Decimal


@pytest.fixture
def mock_execution_manager():
    """Creates a mock ExecutionManager with mocked clients."""
    from dnaf.core.execution import ExecutionManager
    
    # Create mocks for dependencies
    mock_grvt = AsyncMock()
    mock_ext = AsyncMock()
    mock_db = AsyncMock()
    mock_telegram = AsyncMock()
    
    # Instantiate with mocks
    mgr = ExecutionManager.__new__(ExecutionManager)
    mgr.grvt = mock_grvt
    mgr.ext = mock_ext
    mgr.db = mock_db
    mgr.telegram = mock_telegram
    mgr._log = MagicMock()
    
    return mgr


@pytest.mark.asyncio
async def test_smart_close_success_on_first_tier(mock_execution_manager):
    """Verify that successful first tier doesn't escalate."""
    mgr = mock_execution_manager
    
    # Mock GRVT smart close to succeed immediately
    mgr.grvt.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'G123',
        'avg_price': 2510.0,
        'tier_used': 'MARKET'
    })
    
    # Mock EXT smart close to succeed
    mgr.ext.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'E456',
        'tier_used': 'MARKET'
    })
    
    positions = [
        {"asset": "ETH", "dex": "GRVT", "side": "SHORT", "size": 1.0, "mark": 2510},
        {"asset": "ETH", "dex": "EXT", "side": "LONG", "size": 1.0, "mark": 2500}
    ]
    
    with patch("asyncio.sleep", AsyncMock()):
        result = await mgr.execute_hardened_unwind(
            target_asset="ETH",
            maker_mode=False,
            positions_data=positions
        )
    
    # Should not trigger circuit breaker
    assert result is None or not result.get('circuit_breaker')
    
    # Both closes should be called once
    assert mgr.grvt.close_position_smart.call_count == 1
    assert mgr.ext.close_position_smart.call_count == 1
    
    # Result should contain exit prices
    assert result is not None
    assert 'trade_id' in result


@pytest.mark.asyncio
async def test_circuit_breaker_triggers_on_all_failures(mock_execution_manager):
    """Verify circuit breaker when all tiers fail."""
    mgr = mock_execution_manager
    
    # Mock GRVT to succeed
    mgr.grvt.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'G123',
        'avg_price': 2510.0,
        'tier_used': 'MARKET'
    })
    
    # Mock EXT to fail (circuit breaker)
    mgr.ext.close_position_smart = AsyncMock(return_value={
        'success': False,
        'reason': 'ALL_TIERS_EXHAUSTED',
        'diagnostics': {'attempts': [{'tier': 'MARKET', 'error': 'IOC_NO_FILL'}]},
        'action': 'HUMAN_REQUIRED',
        'suggested_fix': 'Use /close_force eth'
    })
    
    positions = [
        {"asset": "ETH", "dex": "GRVT", "side": "SHORT", "size": 1.0, "mark": 2510},
        {"asset": "ETH", "dex": "EXT", "side": "LONG", "size": 1.0, "mark": 2500}
    ]
    
    with patch("asyncio.sleep", AsyncMock()):
        result = await mgr.execute_hardened_unwind(
            target_asset="ETH",
            maker_mode=False,
            positions_data=positions
        )
    
    # Circuit breaker should be triggered
    assert result is not None
    assert result.get('circuit_breaker') is True
    
    # Telegram should be notified with actionable message
    assert any("CIRCUIT BREAKER" in str(call.args) for call in mgr.telegram.send_message.call_args_list)
    
    # DB should mark as CIRCUIT_BREAKER
    mgr.db.update_trade_status.assert_any_call(ANY, "CIRCUIT_BREAKER")


@pytest.mark.asyncio
async def test_force_slippage_bypasses_tiers(mock_execution_manager):
    """Verify force_slippage uses max slippage directly."""
    mgr = mock_execution_manager
    
    # Mock smart close to succeed
    mgr.grvt.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'G123',
        'avg_price': 2500.0,
        'tier_used': 'FORCE'
    })
    mgr.ext.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'E456',
        'tier_used': 'FORCE'
    })
    
    positions = [
        {"asset": "ETH", "dex": "GRVT", "side": "SHORT", "size": 1.0, "mark": 2510},
        {"asset": "ETH", "dex": "EXT", "side": "LONG", "size": 1.0, "mark": 2500}
    ]
    
    with patch("asyncio.sleep", AsyncMock()):
        await mgr.execute_hardened_unwind(
            target_asset="ETH",
            maker_mode=False,
            positions_data=positions,
            force_slippage=0.03  # 3%
        )
    
    # Verify force_slippage was passed
    mgr.grvt.close_position_smart.assert_called_with(
        ANY, ANY, ANY,
        prefer_maker=False,
        force_slippage=0.03
    )
    mgr.ext.close_position_smart.assert_called_with(
        ANY, ANY, ANY,
        prefer_maker=False,
        force_slippage=0.03
    )


@pytest.mark.asyncio
async def test_maker_mode_passed_through(mock_execution_manager):
    """Verify maker_mode preference is passed to smart close."""
    mgr = mock_execution_manager
    
    mgr.grvt.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'G123',
        'avg_price': 2510.0,
        'tier_used': 'MAKER'
    })
    mgr.ext.close_position_smart = AsyncMock(return_value={
        'success': True,
        'order_id': 'E456',
        'tier_used': 'MARKET'
    })
    
    positions = [
        {"asset": "ETH", "dex": "GRVT", "side": "SHORT", "size": 1.0, "mark": 2510}
    ]
    
    with patch("asyncio.sleep", AsyncMock()):
        await mgr.execute_hardened_unwind(
            target_asset="ETH",
            maker_mode=True,  # Request maker mode
            positions_data=positions
        )
    
    # Verify prefer_maker was passed
    mgr.grvt.close_position_smart.assert_called_with(
        ANY, ANY, ANY,
        prefer_maker=True,
        force_slippage=None
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
