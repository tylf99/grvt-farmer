import asyncio
import logging
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_integrated_lite_funding():
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    print("\n--- Testing Integrated Lite Funding ---")
    
    # Fetch rates
    print("Fetching lite funding rates...")
    await client.fetch_lite_funding_rates()
    
    # Check cache
    assets = ['BTC_USDT_Perp', 'ETH_USDT_Perp', 'BERA_USDT_Perp', 'SOL_USDT_Perp']
    
    print(f"{'Asset':<20} | {'Rate':<10} | {'Interval':<8} | {'Annualized APY':<15}")
    print("-" * 60)
    
    for asset in assets:
        data = await client.get_funding_rate(asset)
        if data:
            rate = data['rate']
            interval = data['interval']
            
            # Annualization: (rate * (24/interval) * 365) * 100 for %
            apy = (rate * (24 / interval) * 365) * 100
            
            print(f"{asset:<20} | {rate*100:>8.4f}% | {interval:<8} | {apy:>14.2f}%")
        else:
            print(f"{asset:<20} | {'MISSING':<10} | {'-':<8} | {'-':<15}")

if __name__ == "__main__":
    asyncio.run(test_integrated_lite_funding())
