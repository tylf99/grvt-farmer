import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from datetime import datetime

async def balance_delta_check():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    print(f"🕵️ --- GRVT BALANCE VS FUNDING CORRELATION ---")
    
    try:
        # Fetch account summary (current state)
        summary = await g_client.get_account_summary()
        current_equity = float(summary.get("total_equity", 0))
        
        # Fetch recent funding history
        path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 10}
        resp = await g_client.raw_client._post(True, path, body)
        
        if "result" in resp:
            print(f"\nRecent Funding Events (Last 10):")
            for item in resp["result"]:
                ts = int(item.get("event_time", 0)) // 1000000
                dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                amt = float(item.get("amount", 0))
                inst = item.get("instrument", "")
                print(f"  {dt} | {inst:<20} | Amount: {amt:+.6f}")
        
        # Now, how to prove it? 
        # If I can find a 'balance_history' or similar.
        # Let's try to find if there's an account history endpoint.
        
    except Exception as e:
        print(f"❌ Error: {e}")
    
    await g_client.close()

if __name__ == "__main__":
    asyncio.run(balance_delta_check())
