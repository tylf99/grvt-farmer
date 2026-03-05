import asyncio
import os
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def fetch_recent(env):
    auth = GRVTAuth(env=env)
    g_client = GRVTClient(auth)
    
    since_dt = datetime.now(timezone.utc) - timedelta(days=7)
    since_ns = str(int(since_dt.timestamp() * 1000) * 1000000)
    
    print(f"\n--- {env.upper()} (Last 7 days) ---")
    
    # 1. GRVT Fills
    path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
    body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": since_ns}
    resp = await g_client.raw_client._post(True, path, body)
    fills = resp.get("result", [])
    print(f"Fills: {len(fills)}")
    if fills:
        print(f"Latest fill time: {datetime.fromtimestamp(int(fills[-1].get('event_time',0))//1000000000, tz=timezone.utc)}")

    # 2. Open Orders?
    path = g_client.raw_client.td_rpc + "/v1/orders"
    body = {"sub_account_id": g_client.auth.account_id}
    resp = await g_client.raw_client._post(True, path, body)
    orders = resp.get("result", [])
    print(f"Open Orders: {len(orders)}")

    await g_client.close()

async def main():
    load_dotenv()
    await fetch_recent("testnet")
    await fetch_recent("mainnet")

if __name__ == "__main__":
    asyncio.run(main())
