import asyncio
from datetime import datetime, timedelta, timezone
from dnaf.strategy.optimizer import MarketOptimizer

def test_oi_maximizer():
    # Mock clients (not needed for this static logic)
    optimizer = MarketOptimizer(None, None)
    
    now = datetime.now(timezone.utc)
    
    # Test 1: Just opened
    opened_1 = now - timedelta(hours=10)
    # Test 2: Held for 60h (within 48-96h range)
    opened_2 = now - timedelta(hours=60)
    # Test 3: Held for 100h (above 96h)
    opened_3 = now - timedelta(hours=100)
    
    print(f"Test 1 (Held 10h): Should Close? {optimizer.should_close_position(opened_1)}")
    print(f"Test 2 (Held 60h): Should Close? {optimizer.should_close_position(opened_2)} (Depends on random seed)")
    print(f"Test 3 (Held 100h): Should Close? {optimizer.should_close_position(opened_3)}")
    
    # Verify stability of seed
    res1 = optimizer.should_close_position(opened_2)
    res2 = optimizer.should_close_position(opened_2)
    print(f"Seed Stability Check: {res1 == res2}")

if __name__ == "__main__":
    test_oi_maximizer()
