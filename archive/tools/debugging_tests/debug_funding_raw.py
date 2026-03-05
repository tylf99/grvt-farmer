import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
import json

async def debug_funding():
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    symbol = "BTC_USDT_Perp"
    print(f"Fetching funding for {symbol}...")
    
    # Raw call to see exact structure
    from pysdk import grvt_raw_types as types
    resp = await client.raw_client.funding_rate_v1(
        types.ApiFundingRateRequest(instrument=symbol)
    )
    
    print("\n--- Raw GRVT Funding Response ---")
    if hasattr(resp, 'result'):
        for i, entry in enumerate(resp.result):
            print(f"Entry {i}: {entry.__dict__}")
            if i > 2: break
    else:
        print(f"No result in response: {resp}")

    # Test Extended as well if possible
    from dnaf.auth.extended import ExtendedAuth
    from dnaf.connectors.extended_client import ExtendedClient
    
    try:
        e_auth = ExtendedAuth()
        e_client = ExtendedClient(e_auth)
        e_sym = "BTC-USD"
        print(f"\nFetching funding for Extended {e_sym}...")
        e_rate = await e_client.get_funding_rate(e_sym)
        print(f"Extended Rate: {e_rate}")
    except:
        print("Extended fetch failed (likely no keys).")

if __name__ == "__main__":
    asyncio.run(debug_funding())
