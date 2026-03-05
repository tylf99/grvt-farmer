
def test_logic(grvt_names, ext_names):
    print(f"Testing G:{grvt_names} vs E:{ext_names}")
    g_map = {}
    for i in grvt_names:
        base = i.split('_')[0].upper()
        g_map[base] = i
    
    e_map = {}
    for name in ext_names:
        # Match BTC-USD, BTC_USDT, BTC/USD
        base = name.replace('_', '-').replace('/', '-').split('-')[0].upper()
        e_map[base] = name
        
    common = set(g_map.keys()) & set(e_map.keys())
    print(f"Result: {list(common)}")
    return list(common)

# Scenario 1: Standard names
res1 = test_logic(["BTC_USDT_Perp", "ETH_USDT_Perp"], ["BTC-USD", "ETH-USD", "SOL-USD"])
assert "BTC" in res1 and "ETH" in res1

# Scenario 2: Trailing underscores / Different Quote
res2 = test_logic(["BTC_USDT", "SOL_USDC"], ["BTC-USDT", "SOL-USDC"])
assert "BTC" in res2 and "SOL" in res2

# Scenario 3: Mixed case
res3 = test_logic(["btc_usdt"], ["BTC-USD"])
assert "BTC" in res3

print("\n✅ Parsing Logic Verified.")
