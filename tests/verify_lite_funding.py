import requests
import json
import time

FUNDING_API_URL = 'https://market-data.grvt.io/lite/v1/live_funding_rate_comparison'

def verify_lite_funding():
    print(f"Fetching from: {FUNDING_API_URL}")
    try:
        response = requests.post(FUNDING_API_URL, json={}, headers={'Content-Type': 'application/json'})
        response.raise_for_status()
        data = response.json()
        
        # print(json.dumps(data, indent=2))
        
        items = data.get('e', [])
        print(f"Received {len(items)} instruments.\n")
        
        target_assets = ['BTC_USDT_Perp', 'ETH_USDT_Perp', 'BERA_USDT_Perp', 'SOL_USDT_Perp']
        
        print(f"{'Instrument':<20} | {'Interval':<8} | {'Raw Rate':<10} | {'Annualized APY':<15}")
        print("-" * 65)
        
        for item in items:
            instr = item.get('i')
            if instr in target_assets or len(target_assets) == 0:
                interval = item.get('fi', 8)
                grvt_entry = next((r for r in item.get('fr', []) if r.get('e') == 'grvt'), None)
                
                if grvt_entry:
                    raw_rate = grvt_entry.get('fr', 0.0)
                    # Calculation for annualization
                    # Rate is percentage (e.g. 0.01 for 0.01%)
                    # Daily = raw_rate * (24 / interval)
                    # Annual = Daily * 365
                    daily_rate = raw_rate * (24 / interval)
                    annual_rate = daily_rate * 365
                    
                    print(f"{instr:<20} | {interval:<8} | {raw_rate:>9.4f}% | {annual_rate:>14.2f}%")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    verify_lite_funding()
