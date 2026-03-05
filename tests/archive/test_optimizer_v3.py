import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from dnaf.strategy.optimizer import MarketOptimizer

@pytest.fixture
def mock_clients():
    grvt = AsyncMock()
    ext = AsyncMock()
    return grvt, ext

@pytest.fixture
def optimizer(mock_clients):
    grvt, ext = mock_clients
    return MarketOptimizer(grvt, ext)

@pytest.mark.asyncio
async def test_calculate_smart_direction(optimizer, mock_clients):
    grvt, ext = mock_clients
    
    # CASE 1: GRVT pays 0.1%, EXT pays 0.05%
    # We want to be LONG on GRVT (receive 0.1) and SHORT on EXT (receive -0.05 is wrong, Short on EXT pays -fr_ext)
    # Yield = Side_G * FR_G + Side_E * FR_E
    # Scenario A (G Buy, E Sell): 1 * 0.1 + (-1) * 0.05 = 0.05
    # Scenario B (G Sell, E Buy): -1 * 0.1 + 1 * 0.05 = -0.05
    grvt.get_funding_rate.return_value = Decimal("0.001") # 0.1%
    ext.get_funding_rate.return_value = Decimal("0.0005") # 0.05%
    
    res = await optimizer.calculate_smart_direction("ETH_USDT_Perp", "ETH-USD")
    assert res['grvt'] == "BUY"
    assert res['ext'] == "SELL"
    assert res['yield'] == 0.0005 # (0.001 - 0.0005)

    # CASE 2: GRVT pays -0.1% (Longs pay Shorts), EXT pays 0.05%
    # Scenario A (G Buy, E Sell): -0.1 - 0.05 = -0.15
    # Scenario B (G Sell, E Buy): 0.1 + 0.05 = 0.15 (SELL on GRVT, BUY on EXT)
    grvt.get_funding_rate.return_value = Decimal("-0.001")
    ext.get_funding_rate.return_value = Decimal("0.0005")
    
    res = await optimizer.calculate_smart_direction("ETH_USDT_Perp", "ETH-USD")
    assert res['grvt'] == "SELL"
    assert res['ext'] == "BUY"
    assert res['yield'] == 0.0015

def test_estimate_liquidation_price(optimizer):
    # Base price 2500, Lev 10, Long
    # Formula: 2500 * (1 - 0.1 + 0.05) = 2500 * 0.95 = 2375
    liq_long = optimizer.estimate_liquidation_price(2500, 10, "BUY")
    assert liq_long == 2375.0
    
    # Short: 2500 * (1 + 0.1 - 0.05) = 2500 * 1.05 = 2625
    liq_short = optimizer.estimate_liquidation_price(2500, 10, "SELL")
    assert liq_short == 2625.0
    
    # Lev 1 should have no/very far liq
    assert optimizer.estimate_liquidation_price(2500, 1, "BUY") == 0.0

@pytest.mark.asyncio
async def test_get_pair_metadata(optimizer, mock_clients):
    grvt, ext = mock_clients
    grvt.get_ticker.return_value = {"last_price": 2500.0, "bid": 2499.0, "ask": 2501.0}
    grvt.get_funding_rate.return_value = Decimal("0.0001")
    ext.get_funding_rate.return_value = Decimal("0.00005")
    grvt.get_leverage_limit.return_value = 20
    ext.get_leverage_limit.return_value = 50
    
    res = await optimizer.get_pair_metadata("ETH")
    assert res['price'] == 2500.0
    assert res['max_leverage'] == 20
    assert res['smart_direction']['grvt'] == 'BUY'

def test_check_rebalance(optimizer):
    # Perfectly balanced
    imbalanced, msg = optimizer.check_rebalance(500, 500)
    assert not imbalanced
    
    # 70/30 split (Drift = 0.4)
    imbalanced, msg = optimizer.check_rebalance(700, 300)
    assert imbalanced
    assert "GRVT Heavy" in msg

def test_should_close_position(optimizer):
    # Opened 3 days ago (72 hours)
    # Range is 48-96h. Stable seed based on timestamp.
    opened_at = datetime.now(timezone.utc) - timedelta(days=5)
    assert optimizer.should_close_position(opened_at) == True
    
    opened_at = datetime.now(timezone.utc) - timedelta(hours=10)
    assert optimizer.should_close_position(opened_at) == False
