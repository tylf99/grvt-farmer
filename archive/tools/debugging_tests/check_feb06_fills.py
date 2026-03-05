#!/usr/bin/env python3
"""Check raw fill API response for Feb 06 LINEA trades."""
import asyncio
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from datetime import datetime, timezone

async def main():
    load_dotenv()
    g_client = GRVTClient(GRVTAuth())
    
    # Get fills around Feb 6
    start_dt = datetime(2026, 2, 6, tzinfo=timezone.utc)
    end_dt = datetime(2026, 2, 7, tzinfo=timezone.utc)
    
    start_ns = str(int(start_dt.timestamp() * 1000) * 1000000)
    end_ns = str(int(end_dt.timestamp() * 1000) * 1000000)
    
    path = g_client.raw_client.td_rpc + '/full/v1/fill_history'
    body = {
        'sub_account_id': g_client.auth.account_id,
        'limit': 1000,
        'start_time': start_ns,
        'end_time': end_ns
    }
    resp = await g_client.raw_client._post(True, path, body)
    
    print('=== Feb 06 LINEA Fills ===')
    for item in resp.get('result', []):
        if 'LINEA' in item.get('instrument', ''):
            ts = datetime.fromtimestamp(int(item['event_time']) / 1_000_000_000, tz=timezone.utc)
            print(f"Time: {ts}")
            print(f"Instrument: {item.get('instrument')}")
            print(f"Size: {item.get('size')}")
            print(f"Price: {item.get('price')}")
            print(f"Realized PnL: {item.get('realized_pnl')}")
            print(f"Fee: {item.get('fee')}")
            print(f"Is Buyer: {item.get('is_buyer')}")
            print(f"Is Taker: {item.get('is_taker')}")
            print('---')
    
    await g_client.close()

asyncio.run(main())
