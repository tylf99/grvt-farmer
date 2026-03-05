import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def main():
    print("🔍 debug_scan: Initializing Clients...")
    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    print("Fetching GRVT Instruments...")
    try:
        g_insts = await grvt.get_instruments()
        print(f"✅ GRVT: Found {len(g_insts)} instruments.")
        # print sample
        print(f"Sample GRVT: {g_insts[:5]}")
    except Exception as e:
        print(f"❌ GRVT Failed: {e}")
        return

    print("\nFetching Extended Markets...")
    try:
        e_markets = await ext.get_markets()
        print(f"✅ Extended: Found {len(e_markets)} markets.")
        # print sample structure
        if e_markets:
            m = e_markets[0]
            print(f"Sample Ext Object Type: {type(m)}")
            print(f"Sample Ext Attributes: {dir(m)}")
            # Try to find name
            name = getattr(m, 'name', None) or (m.get('name') if isinstance(m, dict) else None)
            print(f"Sample Ext Name extraction: {name}")
    except Exception as e:
        print(f"❌ Extended Failed: {e}")
        return

    print("\nCalculating Intersection...")
    g_map = {}
    for i in g_insts:
        parts = i.split('_')
        if len(parts) >= 3 and parts[-1] == "Perp":
            base = parts[0]
            g_map[base] = i
    
    e_map = {}
    for m in e_markets:
        name = getattr(m, 'name', None) or (m.get('name') if isinstance(m, dict) else None)
        if name:
            parts = name.split('-')
            if len(parts) >= 2:
                base = parts[0]
                e_map[base] = name
                
    common = set(g_map.keys()) & set(e_map.keys())
    print(f"\n✅ INTERSECTION ({len(common)} PAIRS):")
    print(sorted(list(common)))

if __name__ == "__main__":
    asyncio.run(main())
