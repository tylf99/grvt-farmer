import asyncio
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def deep_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)

    print("🕵️ --- DEEP VOLUME & COST AUDIT (SINCE JAN 1) ---")
    
    # 1. GRVT DEEP SCAN
    print("\n[GRVT] Scanning all-time fills...")
    try:
        # Use a very early start time
        start_ts = int(datetime(2026, 1, 1).timestamp() * 1000)
        start_ns = str(start_ts * 1000000)
        
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        # Try both without and with start_time/cursor to be exhaustive
        body = {"sub_account_id": g_auth.account_id, "limit": 1000}
        resp = await g_client.raw_client._post(True, path, body)
        
        fills = resp.get("result", [])
        print(f"Found {len(fills)} fills in recent buffer.")
        
        for f in fills:
            ts_ms = int(f.get("event_time", 0)) // 1000000
            dt = datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M')
            vol = float(f.get("size", 0)) * float(f.get("price", 0))
            print(f"  {dt} | {f.get('instrument'):<20} | Vol: ${vol:>10.2f}")
            
    except Exception as e:
        print(f"❌ GRVT Audit Error: {e}")

    # 2. EXT DEEP SCAN
    print("\n[EXT] Scanning all-time positions...")
    try:
        resp = await e_client.sdk_client.account.get_positions_history(limit=100)
        if resp.data:
            print(f"Found {len(resp.data)} closed positions.")
            for p in resp.data:
                ts_open = datetime.fromtimestamp(int(p.created_time) / 1000).strftime('%Y-%m-%d %H:%M')
                ts_close = datetime.fromtimestamp(int(p.closed_time) / 1000).strftime('%Y-%m-%d %H:%M')
                vol = float(p.size) * (float(p.open_price) + float(p.exit_price))
                print(f"  {ts_open} -> {ts_close} | {p.market:<10} | Vol: ${vol:>10.2f}")
    except Exception as e:
        print(f"❌ EXT Audit Error: {e}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(deep_audit())
