import asyncio
import os
from datetime import datetime, timezone
from dotenv import load_dotenv

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def test():
    load_dotenv()
    g_client = GRVTClient(GRVTAuth())
    
    since_dt = datetime(2026, 1, 14, tzinfo=timezone.utc)
    since_ns = str(int(since_dt.timestamp() * 1000) * 1000000)
    
    cursor = None
    total = 0
    pages = 0
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": since_ns, "cursor": cursor}
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        print(f"Page {pages}: got {len(res)} items, cursor={resp.get('cursor')}")
        total += len(res)
        pages += 1
        if not res: break
        if len(res) < 1000: break
        cursor = resp.get("cursor")
        if not cursor: break

    print(f"Total GRVT fills: {total}")
    await g_client.close()

if __name__ == "__main__":
    asyncio.run(test())
