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
    # Note: raw_client.funding_rate_v1 takes a types.ApiFundingRateRequest object.
    # If the object doesn't have agg_type field, we might need to use a raw dict or see if we can hack it.
    
    # Let's check if we can pass extra fields via dict
    from dacite import from_dict
    
    print(f"Testing {symbol} with different aggregation types...")
    
    # Type 1: FUNDING_INTERVAL (Default)
    # Type 2: ONE_HOURLY
    # Type 4: EIGHT_HOURLY
    
    for agg in [None, 1, 2, 3, 4]:
        print(f"\n--- Testing agg_type={agg} ---")
        try:
            # We bypass the constructor and add the field if it doesn't exist?
            # Or use a manual _post call if available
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
