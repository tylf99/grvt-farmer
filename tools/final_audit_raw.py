import asyncio
import os
import httpx
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from datetime import datetime

async def final_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    e_auth = ExtendedAuth()
    
    print(f"🕵️ --- FINAL DEPOSIT & BALANCE AUDIT ---")
    
    async with httpx.AsyncClient() as client:
        # 1. GRVT
        # Using the likely correct URL and auth header if needed (apiKey)
        try:
             # GRVT often uses API key in header for raw requests
             g_headers = {"Grvt-Api-Key": os.getenv("GRVT_API_KEY", "")}
             url = "https://api.grvt.io/full/v1/transfer_history"
             # Use account_id from auth
             resp = await client.post(url, json={"sub_account_id": g_auth.account_id, "limit": 100}, headers=g_headers)
             if resp.status_code == 200:
                 res = resp.json().get("result", [])
                 print("\n[GRVT] Transfer History:")
                 for t in res:
                     ts = int(t.get("event_time", 0)) // 1000000
                     dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %X')
                     amt = float(t.get('amount', 0))
                     if amt != 0:
                         print(f"  {dt} | ${amt:>10.2f} | {t.get('asset')}")
             else:
                 print(f"  ❌ GRVT Status: {resp.status_code} - {resp.text}")
        except Exception as e:
             print(f"  ❌ GRVT Error: {e}")

        # 2. EXT
        try:
             url = "https://api.extended.exchange/user/assetOperations"
             headers = {"api-key": e_auth.api_key}
             resp = await client.get(url, headers=headers, params={"limit": 100})
             if resp.status_code == 200:
                 res = resp.json().get("data", [])
                 print("\n[EXT] Asset Operations (Deposits/Withdrawals):")
                 for op in res:
                     ts = int(op.get("createdTime", 0))
                     dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %X')
                     amt = float(op.get('amount', 0))
                     print(f"  {dt} | ${amt:>10.2f} | {op.get('type')}")
             else:
                 print(f"  ❌ EXT Status: {resp.status_code}")
        except Exception as e:
             print(f"  ❌ EXT Error: {e}")

if __name__ == "__main__":
    asyncio.run(final_audit())
