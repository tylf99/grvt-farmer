import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime
import json

async def bera_exhaustive_check():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    print(f"🕵️ --- BERA EXHAUSTIVE FORENSIC ---")
    
    try:
        # 1. EXT Details
        print("\n[EXT] All BERA-USD Position History (Last 5):")
        resp = await e_client.sdk_client.account.get_positions_history(limit=50)
        for p in resp.data:
            if "BERA" in getattr(p, 'market', ''):
                bd = getattr(p, 'realised_pnl_breakdown', None)
                print(f"  ID: {p.id} | Side: {p.side} | rPnL: {p.realised_pnl}")
                print(f"    Breakdown: {bd.__dict__ if bd else 'N/A'}")
                print(f"    Prices: Open={p.open_price}, Exit={p.exit_price}, Sz={p.size}")

        # 2. GRVT Fills & Funding
        print("\n[GRVT] BERA Fills & Realized PnL:")
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 100}
        resp_g = await g_client.raw_client._post(True, path, body)
        if "result" in resp_g:
            for f in resp_g["result"]:
                if "BERA" in f.get("instrument", ""):
                    print(f"  Fill: {f.get('trade_id')} | Price: {f.get('price')} | Sz: {f.get('size')} | rPnL: {f.get('realized_pnl')} | Fee: {f.get('fee')}")

        print("\n[GRVT] BERA Funding History:")
        f_path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        f_body = {"sub_account_id": g_auth.account_id, "limit": 20}
        f_resp = await g_client.raw_client._post(True, f_path, f_body)
        if "result" in f_resp:
            for item in f_resp["result"]:
                if "BERA" in item.get("instrument", ""):
                    print(f"  Time: {item.get('event_time')} | Amount: {item.get('amount')} | Rate: {item.get('funding_rate')}")

    except Exception as e:
        print(f"❌ Error: {e}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(bera_exhaustive_check())
