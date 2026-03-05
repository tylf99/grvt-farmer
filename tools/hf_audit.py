import asyncio
import os
import httpx
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from datetime import datetime

async def high_fidelity_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    e_auth = ExtendedAuth()
    
    print(f"🕵️ --- HIGH FIDELITY AUDIT ---")
    
    async with httpx.AsyncClient() as client:
        # 1. GRVT Sub-account Transfer History (The most likely source of funds)
        try:
             url = "https://api.grvt.io/full/v1/transfer_history"
             # Search for ALL history (no time filter)
             resp = await client.post(url, json={"sub_account_id": g_auth.account_id, "limit": 100})
             if resp.status_code == 200:
                 res = resp.json().get("result", [])
                 print("\n[GRVT] Transfer History:")
                 for t in res:
                     ts = int(t.get("event_time", 0)) // 1000000
                     dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                     amt = float(t.get('amount', 0))
                     if amt != 0:
                         print(f"  {dt} | ${amt:>10.2f} | {t.get('asset')}")
        except Exception as e:
             print(f"  ❌ GRVT Error: {e}")

        # 2. EXT Asset Operations (All time)
        try:
             url = "https://api.extended.exchange/user/assetOperations"
             headers = {"api-key": e_auth.api_key}
             resp = await client.get(url, headers=headers, params={"limit": 100})
             if resp.status_code == 200:
                 res = resp.json().get("data", [])
                 print("\n[EXT] Asset Operations:")
                 for op in res:
                     ts = int(op.get("createdTime", 0))
                     dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                     amt = float(op.get('amount', 0))
                     print(f"  {dt} | ${amt:>10.2f} | {op.get('type')}")
        except Exception as e:
             print(f"  ❌ EXT Error: {e}")

if __name__ == "__main__":
    asyncio.run(high_fidelity_audit())
