import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from datetime import datetime

async def grvt_funding_rate_check():
    load_dotenv()
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    print(f"🕵️ --- GRVT BERA FUNDING RATE CHECK ---")
    
    try:
        # Get funding rate history for BERA
        # Usually /full/v1/funding_rate_history
        path = g_client.raw_client.td_rpc + "/full/v1/funding_rate_history"
        # BERA_USDT_Perp or similar
        # Let's try to find the correct instrument name first
        body = {"instrument": "BERA_USDT_Perp", "limit": 20}
        resp = await g_client.raw_client._post(True, path, body)
        
        if "result" in resp:
            print("\n[GRVT] BERA Funding Rate History:")
            for item in resp["result"]:
                ts = int(item.get("event_time", 0)) // 1000000
                dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                rate = float(item.get("funding_rate", 0))
                # If rate is positive, Long pays Short.
                # If rate is negative, Short pays Long.
                print(f"  {dt} | Rate: {rate:+.8f} | {'Long pays Short' if rate > 0 else 'Short pays Long'}")
        
    except Exception as e:
        print(f"  ❌ Error: {e}")

    await g_client.close()

if __name__ == "__main__":
    asyncio.run(grvt_funding_rate_check())
