#!/usr/bin/env python3
"""Check raw funding API response."""
import asyncio
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from datetime import datetime, timezone

async def main():
    load_dotenv()
    g_client = GRVTClient(GRVTAuth())
    
    since_dt = datetime(2026, 2, 6, tzinfo=timezone.utc)
    since_ns = str(int(since_dt.timestamp() * 1000) * 1000000)
    
    path = g_client.raw_client.td_rpc + '/full/v1/funding_payment_history'
    body = {'sub_account_id': g_client.auth.account_id, 'limit': 5, 'start_time': since_ns}
    resp = await g_client.raw_client._post(True, path, body)
    
    print('=== Sample Funding Response ===')
    for item in resp.get('result', [])[:3]:
        print(f"instrument: {item.get('instrument')}")
        print(f"amount: {item.get('amount')}")
        print(f"event_time: {item.get('event_time')}")
        print('---')
    
    await g_client.close()

asyncio.run(main())
