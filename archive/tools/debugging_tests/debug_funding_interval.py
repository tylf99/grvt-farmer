import asyncio
import json
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def main():
    print("🔍 Fetching Funding Rate Data...")
    
    # Init Clients
    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    # 1. Fetch GRVT Funding
    print("\n--- GRVT Funding (ETH_USDT_Perp) ---")
    try:
        rate = await grvt.get_funding_rate("ETH_USDT_Perp")
        print(f"Parsed Rate: {rate} ({float(rate)*100:.6f}%)")
        
        # Deep inspection
        resp = await grvt.raw_client.funding_rate_v1(
            # Using the imported types from the client logic
            # We need to see how the client imports types.
            # actually we can just use the wrapper access if possible or raw client 
             type("ApiFundingRateRequest", (object,), {"instrument": "ETH_USDT_Perp"}) # Hack? No let's use the client's internal valid request if we can replicate it
        )
        # Actually easiest way is to modify the client temporarily or just print what we have
        # The GRVTClient.get_funding_rate method does:
        # resp = await self.raw_client.funding_rate_v1(...)
        # let's copy that logic here but import types properly
        from grvt.raw_client import types
        resp = await grvt.raw_client.funding_rate_v1(
            types.ApiFundingRateRequest(instrument="ETH_USDT_Perp")
        )
        print(f"\nRaw Result Type: {type(resp.result)}")
        if resp.result:
             first_item = resp.result[0]
             print(f"First Item Attributes: {dir(first_item)}")
             print(f"First Item Dict: {first_item.__dict__ if hasattr(first_item, '__dict__') else first_item}")
        
    except Exception as e:
        print(f"GRVT Error: {e}")

    # 2. Fetch Extended Funding
    print("\n--- Extended Funding (ETH-USD) ---")
    try:
        # Calls get_funding_rate
        rate = await ext.get_funding_rate("ETH-USD")
        print(f"Parsed Rate: {rate} ({float(rate)*100:.6f}%)")
    except Exception as e:
        print(f"Ext Error: {e}")
        
    print("\n✅ Done.")

if __name__ == "__main__":
    asyncio.run(main())
