import asyncio
import os
import sys
from decimal import Decimal

# Setup paths
sys.path.append("/root/grvt-farmer")
os.environ["DNAF_ENV"] = "mainnet"

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def dump_positions():
    grvt_auth = GRVTAuth()
    ext_auth = ExtendedAuth()
    
    grvt = GRVTClient(grvt_auth)
    ext = ExtendedClient(ext_auth)
    
    print("--- GRVT Positions ---")
    try:
        grvt_p = await grvt.get_positions()
        for p in grvt_p.get("result", []):
            print(f"  {p.instrument}: size={p.size}, entry={p.entry_price}")
    except Exception as e:
        print(f"GRVT Error: {e}")
        
    print("\n--- Extended Positions ---")
    try:
        ext_p = await ext.get_positions()
        for p in ext_p.get("positions", []):
            print(f"  {p.get('market')}: size={p.get('size')}, entry={p.get('entry_price')}")
    except Exception as e:
        print(f"Extended Error: {e}")

if __name__ == "__main__":
    asyncio.run(dump_positions())
