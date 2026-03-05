import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime
import json

async def bera_triple_check():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    print(f"🕵️ --- BERA TRADE FORENSIC RE-VERIFICATION ---")
    
    try:
        # 1. EXT Trade (The specific ID from before)
        target_id = 2022918256670539776
        resp = await e_client.sdk_client.account.get_positions_history(limit=50)
        
        target = None
        for p in resp.data:
            if getattr(p, 'id') == target_id:
                 target = p
                 break
        
        if target:
            print(f"\n[EXT] Trade Details:")
            print(f"  ID:          {target.id}")
            print(f"  Market:      {target.market}")
            # SIDE is CRITICAL
            print(f"  Side:        {getattr(target, 'side', 'N/A')}")
            print(f"  Size:        {target.size}")
            print(f"  Open Price:  {target.open_price}")
            print(f"  Exit Price:  {target.exit_price}")
            
            bd = getattr(target, 'realised_pnl_breakdown', None)
            print(f"  - Trade PnL: {getattr(bd, 'trade_pnl', 0)}")
            print(f"  - Funding:   {getattr(bd, 'funding_fees', 0)}")
            print(f"  - Fees:      {getattr(bd, 'open_fees', 0) + getattr(bd, 'close_fees', 0)}")
            print(f"  - Total PnL: {target.realised_pnl}")
            
            # MATH CHECK:
            # Does (Total - Trade - Fees) = Funding?
            calculated_funding = float(target.realised_pnl) - float(bd.trade_pnl) - (float(bd.open_fees) + float(bd.close_fees))
            print(f"  Calculated Funding Component: {calculated_funding}")
            
        # 2. MATCHING GRVT FILL
        # Looking for BERA shorts if EXT was long, or vice-versa
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 100}
        resp_g = await g_client.raw_client._post(True, path, body)
        
        print("\n[GRVT] Matching Fills (Window):")
        if "result" in resp_g:
            for f in resp_g["result"]:
                if "BERA" in f.get("instrument", ""):
                    ts = int(f.get("event_time", 0)) // 1000000
                    dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                    # Window: 2026-02-15 14:17 -> 2026-02-17 08:33
                    if ts >= 1739600000000: # Fast filter around Feb 15+
                        print(f"  {dt} | Side: {f.get('side')} | Price: {f.get('price')} | Sz: {f.get('size')} | rPnL: {f.get('realized_pnl')}")

    except Exception as e:
        print(f"❌ Error: {e}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(bera_triple_check())
