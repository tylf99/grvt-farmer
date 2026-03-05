import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def verify_monitor_pipeline():
    print("🔍 Starting Monitor Logic Verification...")
    load_dotenv()
    
    # 1. Initialize Clients
    try:
        grvt = GRVTClient(GRVTAuth())
        ext = ExtendedClient(ExtendedAuth())
        print("✅ Clients Initialized")
    except Exception as e:
        print(f"❌ Client Init Failed: {e}")
        return

    # 2. Fetch Instruments
    print("\n--- GRVT Fetch ---")
    try:
        g_insts = await grvt.get_instruments()
        print(f"✅ Found {len(g_insts)} GRVT Instruments")
        if g_insts: print(f"  Sample: {g_insts[:3]}")
    except Exception as e:
        print(f"❌ GRVT Fetch Failed: {e}")

    print("\n--- Extended Fetch ---")
    try:
        e_markets = await ext.get_markets()
        print(f"✅ Found {len(e_markets)} Extended Markets")
        # Extract names for sample
        e_names = []
        for m in e_markets:
            name = getattr(m, 'name', None) or getattr(m, 'market_name', None)
            if not name and isinstance(m, dict): name = m.get('name')
            if name: e_names.append(name)
        if e_names: print(f"  Sample: {e_names[:3]}")
    except Exception as e:
        print(f"❌ Extended Fetch Failed: {e}")

    # 3. Intersection Logic
    print("\n--- Intersection Logic ---")
    g_map = {}
    for i in g_insts:
        base = i.split('_')[0].upper()
        g_map[base] = i
    
    e_map = {}
    for name in e_names:
        base = name.replace('_', '-').split('-')[0].upper()
        e_map[base] = name
        
    common = set(g_map.keys()) & set(e_map.keys())
    print(f"✅ Intersection: Found {len(common)} common assets: {list(common)}")
    
    if not common:
        print("❌ CRITICAL: No common assets found. This is why the monitor is empty.")
        print(f"  GRVT Bases: {list(g_map.keys())[:5]}")
        print(f"  EXT Bases: {list(e_map.keys())[:5]}")
        return

    # 4. Rate Fetching Logic
    print("\n--- Rate Fetching (Probe first 2) ---")
    for base in list(common)[:2]:
        g_sym = g_map[base]
        e_sym = e_map[base]
        print(f"  Probing {base} (G:{g_sym}, E:{e_sym})...")
        try:
            g_rate = await grvt.get_funding_rate(g_sym)
            print(f"    GRVT Rate: {g_rate}")
        except Exception as e:
            print(f"    ❌ GRVT Rate Error: {e}")
            
        try:
            e_rate = await ext.get_funding_rate(e_sym)
            print(f"    EXT Rate: {e_rate}")
        except Exception as e:
            print(f"    ❌ EXT Rate Error: {e}")

    await grvt.close()
    await ext.close()
    print("\n✅ Verification Script Complete.")

if __name__ == "__main__":
    asyncio.run(verify_monitor_pipeline())
