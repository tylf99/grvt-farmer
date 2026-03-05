import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types
from datetime import datetime
import json

async def perform_broad_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    print(f"📊 --- BROAD FORENSIC AUDIT (All History) ---")
    
    # --- GRVT EQUITY ---
    g_summary = await g_client.get_account_summary()
    g_equity = float(g_summary.get("total_equity") or 0)
    print(f"GRVT Equity: ${g_equity:,.2f}")
    
    # --- EXT EQUITY ---
    e_bal = await e_client.get_balances()
    e_equity = float(e_bal.get("total_equity") or 0)
    print(f"EXT Equity:  ${e_equity:,.2f}")

    # --- GRVT HISTORY ---
    try:
        path = g_client.raw_client.td_rpc + "/full/v1/transfer_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 100}
        resp = await g_client.raw_client._post(True, path, body)
        if "result" in resp:
            print("\nGRVT Transfers:")
            for t in resp["result"]:
                ts = int(t.get("event_time", 0)) // 1000000
                dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                amt = float(t.get("amount", 0))
                print(f"  {dt} | ${amt:>10.2f}")
    except Exception as e:
        print(f"  ❌ GRVT History Error: {e}")

    # --- EXT HISTORY ---
    try:
        # Check AccountTrades history for fees/funding evidence
        trades = await e_client.get_trades(limit=10)
        print("\nEXT Recent Trades:")
        for t in trades:
            # Check for realised_pnl if it exists in trade data
            print(f"  {t.get('market')} | Side: {t.get('side')} | Size: {t.get('amount')} | PnL: {t.get('realised_pnl', 'N/A')}")
            
        # Try to find transfers via AccountModule properties
        print("\nSearching EXT Account modules...")
        session = await e_client.sdk_client.account.get_session()
        # Common REST endpoint for X10
        url = "https://api.extended.exchange/user/assetOperations?limit=20"
        headers = {"api-key": e_auth.api_key}
        resp = await session.get(url, headers=headers)
        if resp.status == 200:
             data = await resp.json()
             print("EXT Asset Operations (Deposits):")
             if "data" in data:
                 for op in data["data"]:
                     ts = int(op.get("createdTime", 0))
                     dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                     amt = float(op.get("amount", 0))
                     print(f"  {dt} | ${amt:>10.2f} | {op.get('type')}")
        else:
             print(f"  ❌ EXT Status: {resp.status}")

    except Exception as e:
        print(f"  ❌ EXT Broad Error: {e}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(perform_broad_audit())
