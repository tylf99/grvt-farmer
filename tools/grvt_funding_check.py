import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime

async def grvt_funding_check():
    load_dotenv()
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    print(f"🕵️ --- GRVT BERA FUNDING SIGN CHECK ---")
    
    try:
        f_path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        f_body = {"sub_account_id": g_auth.account_id, "limit": 10}
        f_resp = await g_client.raw_client._post(True, f_path, f_body)
        
        if "result" in f_resp:
            for item in f_resp["result"]:
                inst = item.get("instrument", "")
                amt = float(item.get("amount", 0))
                fr = item.get("funding_rate", "N/A")
                sz = item.get("size", "N/A")
                print(f"  Inst: {inst} | Rate: {fr} | Size: {sz} | Amount: {amt}")
        
    except Exception as e:
        print(f"  ❌ Error: {e}")

    await g_client.close()

if __name__ == "__main__":
    asyncio.run(grvt_funding_check())
