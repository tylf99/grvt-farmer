import asyncio
import os
from datetime import datetime, timezone
from dotenv import load_dotenv

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def debug():
    auth = GRVTAuth(env="mainnet")
    g_client = GRVTClient(auth)

    since_dt = datetime(2026, 1, 14, tzinfo=timezone.utc)
    since_ns = str(int(since_dt.timestamp() * 1000) * 1000000)

    path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
    body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": since_ns}
    resp = await g_client.raw_client._post(True, path, body)
    
    fills = resp.get("result", [])
    print(f"MAINNET Fills: {len(fills)}")
    if fills:
        first = fills[0]
        last = fills[-1]
        print(f"First timestamp: {datetime.fromtimestamp(int(first.get('event_time',0))//1000000000, tz=timezone.utc)}")
        print(f"Last timestamp:  {datetime.fromtimestamp(int(last.get('event_time',0))//1000000000, tz=timezone.utc)}")
    
    await g_client.close()

if __name__ == "__main__":
    load_dotenv()
    asyncio.run(debug())
