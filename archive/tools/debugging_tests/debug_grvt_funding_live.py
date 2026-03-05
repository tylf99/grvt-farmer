import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from pysdk import grvt_raw_types as types
from decimal import Decimal

async def inspect_grvt_funding():
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    symbols = ["BTC_USDT_Perp", "ETH_USDT_Perp", "SOL_USDT_Perp"]
    
    for symbol in symbols:
        print(f"\n--- Checking {symbol} ---")
        # Fetch last 5 funding rates
        resp = await client.raw_client.funding_rate_v1(
            types.ApiFundingRateRequest(instrument=symbol, limit=5)
        )
        
        if hasattr(resp, "result") and resp.result:
            for i, rate in enumerate(resp.result):
                print(f"[{i}] Time: {rate.funding_time}, Rate: {rate.funding_rate}, 8h_Avg: {rate.funding_rate_8_h_avg}")
            
            if len(resp.result) >= 2:
                # Time is in nanoseconds
                t1 = int(resp.result[0].funding_time)
                t2 = int(resp.result[1].funding_time)
                diff_sec = (t1 - t2) / 1e9
                hours = diff_sec / 3600
                print(f"Detected Interval: {hours:.1f} hours")
        else:
            print(f"No results for {symbol}")

if __name__ == "__main__":
    asyncio.run(inspect_grvt_funding())
