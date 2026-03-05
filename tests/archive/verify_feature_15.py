from dnaf.strategy.optimizer import MarketOptimizer

def test_rebalance():
    optimizer = MarketOptimizer(None, None)
    
    # Case 1: Balanced
    is_imb, msg = optimizer.check_rebalance(1000, 1000)
    print(f"Balanced (1000/1000): {is_imb}, Msg: {msg}")
    
    # Case 2: Slightly imbalanced (20% drift) -> 60/40
    # grvt_weight = 0.6. drift = abs(0.6-0.5)*2 = 0.2
    is_imb, msg = optimizer.check_rebalance(1200, 800)
    print(f"60/40 Split: {is_imb}, Msg: {msg}")
    
    # Case 3: Highly imbalanced (40% drift) -> 70/30
    # grvt_weight = 0.7. drift = abs(0.7-0.5)*2 = 0.4
    is_imb, msg = optimizer.check_rebalance(1400, 600)
    print(f"70/30 Split: {is_imb}, Msg: {msg}")

if __name__ == "__main__":
    test_rebalance()
