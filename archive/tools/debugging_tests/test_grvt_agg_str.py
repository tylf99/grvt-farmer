import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from pysdk import grvt_raw_types as types
import json

async def test_agg_types():
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    symbol = "BTC_USDT_Perp"
    
    # Try different values for 'agg_type' in the dict passed to raw_client
    # Let's try string values as the docs say 'ONE_HOURLY' etc
    
    for agg in [None, "FUNDING_INTERVAL", "ONE_HOURLY", "FOUR_HOURLY", "EIGHT_HOURLY"]:
        print(f"\n--- Testing agg_type={agg} ---")
        try:
            rpc = client.raw_client.md_rpc + "/full/v1/funding"
            payload = {
                "instrument": symbol,
                "limit": 1
            }
            if agg is not None:
                payload["agg_type"] = agg
                
            async with client.raw_client._session.post(rpc, json=payload) as resp:
                data = await resp.json()
                if "result" in data and data["result"]:
                    rate_obj = data["result"][0]
                    print(f"Result: {rate_obj}")
                else:
                    print(f"No result: {data}")
        except Exception as e:
            print(f"Error testing agg_type={agg}: {e}")

if __name__ == "__main__":
    asyncio.run(test_agg_types())
