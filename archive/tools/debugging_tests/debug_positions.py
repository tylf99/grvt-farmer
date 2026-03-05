
import asyncio
import logging
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pprint import pprint

async def main():
    print("--- Debugging Positions ---")
    
    # Check GRVT
    try:
        print("\n[GRVT] Fetching...")
        grvt = GRVTClient(GRVTAuth())
        pos = await grvt.get_positions()
        print(f"GRVT Raw Response Type: {type(pos)}")
        print("GRVT Raw Data:")
        pprint(pos)
    except Exception as e:
        print(f"GRVT Error: {e}")

    # Check Extended
    try:
        print("\n[Extended] Fetching...")
        ext = ExtendedClient(ExtendedAuth())
        pos = await ext.get_positions()
        print(f"Extended Raw Response Type: {type(pos)}")
        print("Extended Raw Data:")
        pprint(pos)
    except Exception as e:
        print(f"Extended Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
