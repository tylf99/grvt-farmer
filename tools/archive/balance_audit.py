#!/usr/bin/env python3
"""
Pull balance history from both platforms to verify PnL.
"""
import asyncio
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime, timezone


async def get_grvt_balance_history(g_client, start_dt):
    """Get GRVT sub-account history for balance tracking."""
    since_ns = str(int(start_dt.timestamp() * 1000) * 1000000)
    
    # Try sub-account history endpoint
    path = g_client.raw_client.td_rpc + "/full/v1/sub_account_history"
    body = {
        "sub_account_id": g_client.auth.account_id,
        "limit": 1000,
        "start_time": since_ns
    }
    resp = await g_client.raw_client._post(True, path, body)
    
    return resp.get("result", [])


async def get_grvt_current_balance(g_client):
    """Get current GRVT balance."""
    path = g_client.raw_client.td_rpc + "/full/v1/sub_account_summary"
    body = {"sub_account_id": g_client.auth.account_id}
    resp = await g_client.raw_client._post(True, path, body)
    return resp.get("result", {})


async def get_ext_current_balance(e_client):
    """Get current EXT balance."""
    resp = await e_client.sdk_client.account.get_account()
    return resp


async def main():
    load_dotenv()
    
    print("=== BALANCE AUDIT ===")
    
    g_client = GRVTClient(GRVTAuth())
    e_client = ExtendedClient(ExtendedAuth())
    
    start_dt = datetime(2026, 1, 14, tzinfo=timezone.utc)
    
    # Get GRVT balance history
    print("\n1. Fetching GRVT sub-account history...")
    history = await get_grvt_balance_history(g_client, start_dt)
    print(f"   Found {len(history)} history entries")
    
    if history:
        print("\n   First 5 entries:")
        for h in history[:5]:
            print(f"   - {h}")
    
    # Get current balances
    print("\n2. Fetching current GRVT balance...")
    grvt_balance = await get_grvt_current_balance(g_client)
    print(f"   GRVT Balance: {grvt_balance}")
    
    print("\n3. Fetching current EXT balance...")
    ext_balance = await get_ext_current_balance(e_client)
    print(f"   EXT Balance: {ext_balance}")
    
    await g_client.close()
    await e_client.close()


if __name__ == "__main__":
    asyncio.run(main())
