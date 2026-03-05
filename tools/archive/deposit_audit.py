#!/usr/bin/env python3
"""
Pull deposit history from both platforms.
"""
import asyncio
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime, timezone
import pysdk.grvt_raw_types as types


async def get_grvt_deposits(g_client, start_dt):
    """Get GRVT deposit history."""
    since_ns = str(int(start_dt.timestamp() * 1000) * 1000000)
    
    # Try deposit history endpoint
    req = types.ApiDepositHistoryRequest(
        sub_account_id=g_client.auth.account_id,
        limit=100,
        start_time=since_ns
    )
    resp = await g_client.raw_client.deposit_history_v1(req)
    return resp


async def get_ext_deposits(e_client):
    """Get EXT deposit/transfer history."""
    # Check for transfer history
    resp = await e_client.sdk_client.account.get_transfers()
    return resp


async def main():
    load_dotenv()
    
    print("=== DEPOSIT HISTORY AUDIT ===")
    
    g_client = GRVTClient(GRVTAuth())
    e_client = ExtendedClient(ExtendedAuth())
    
    start_dt = datetime(2026, 1, 1, tzinfo=timezone.utc)
    
    # Get GRVT deposits
    print("\n1. Fetching GRVT deposit history...")
    try:
        grvt_deposits = await get_grvt_deposits(g_client, start_dt)
        print(f"   GRVT Deposits: {grvt_deposits}")
    except Exception as e:
        print(f"   Error: {e}")
    
    # Get EXT transfers
    print("\n2. Fetching EXT transfer history...")
    try:
        ext_transfers = await get_ext_deposits(e_client)
        print(f"   EXT Transfers: {ext_transfers}")
    except Exception as e:
        print(f"   Error: {e}")
    
    await g_client.close()
    await e_client.close()


if __name__ == "__main__":
    asyncio.run(main())
