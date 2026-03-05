import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime

async def forensic_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    print(f"🕵️ --- SDK-BASED FORENSIC AUDIT (SINCE JAN 13) ---")
    
    # --- GRVT ---
    try:
        # Use CCXT-style or raw client directly
        path = g_client.raw_client.td_rpc + "/full/v1/transfer_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 100}
        resp = await g_client.raw_client._post(True, path, body)
        
        print("\n[GRVT] Transfers Found:")
        if "result" in resp:
            for t in resp["result"]:
                ts = int(t.get("event_time", 0)) // 1000000
                dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                print(f"  {dt} | ${float(t.get('amount', 0)):>10.2f} | {t.get('asset')}")
    except Exception as e:
        print(f"  ❌ GRVT Error: {e}")

    # --- EXT ---
    try:
        # Fetch trades to check PnL composition evidence
        print("\n[EXT] Analyzing Trade PnL Breakdown...")
        # X10 API get_positions_history
        # This is where the RealisedPnlBreakdownModel is found
        # We'll use get_positions_history to see all-time closed trades
        resp = await e_client.sdk_client.account.get_positions_history(limit=20)
        if hasattr(resp, "data") and resp.data:
            for p in resp.data:
                 # Check for the breakdown
                 bd = getattr(p, 'realised_pnl_breakdown', None)
                 print(f"  Trade {getattr(p, 'id')} | Total PnL: {getattr(p, 'realised_pnl')} | Funding: {getattr(bd, 'funding_fees') if bd else 'N/A'}")
        
    except Exception as e:
        print(f"  ❌ EXT Error: {e}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(forensic_audit())
