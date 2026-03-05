import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def balance_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)

    print("🕵️ --- DEFINITIVE BALANCE RECONCILIATION ---")
    
    # 1. Fetch Current Equity
    try:
        e_bal = await e_client.get_balances()
        e_equity = float(e_bal.get("total_equity", 0))
    except Exception as e:
        print(f"Error fetching EXT balance: {e}")
        e_equity = 0.0
    
    try:
        g_sum = await g_client.get_account_summary()
        g_equity = float(g_sum.get("total_equity", 0))
    except Exception as e:
        print(f"Error fetching GRVT balance: {e}")
        g_equity = 0.0
    
    total_equity = e_equity + g_equity
    print(f"Current Total Equity: ${total_equity:,.2f}  (EXT: ${e_equity:,.2f}, GRVT: ${g_equity:,.2f})")

    # 2. Fetch All Deposits/Withdrawals
    total_deposited = 0.0
    
    print("\n[EXT] Fetching Transfers...")
    try:
        e_transfers = await e_client.sdk_client.account.get_transfers_history(limit=100)
        for t in e_transfers.data:
            amount = float(t.amount)
            # In EXT API, created_time might be a string or int
            ts = int(t.created_time)
            dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d')
            print(f"  {dt} | {t.type:<10} | ${amount:>+10.2f}")
            # Extended API: amount is positive for deposits, negative for withdrawals.
            total_deposited += amount
    except Exception as e:
        print(f"Error fetching EXT transfers: {e}")

    print("\n[GRVT] Fetching Transfers...")
    try:
        g_path = g_client.raw_client.td_rpc + "/full/v1/transfer_history"
        g_body = {"sub_account_id": g_auth.account_id, "limit": 100}
        g_resp = await g_client.raw_client._post(True, g_path, g_body)
        for t in g_resp.get("result", []):
            amount = float(t.get("amount", 0))
            ts_ns = int(t.get("event_time", 0))
            dt = datetime.fromtimestamp(ts_ns // 1000000000).strftime('%Y-%m-%d')
            print(f"  {dt} | {t.get('type'):<10} | ${amount:>+10.2f}")
            # On GRVT: amount is positive for deposits, negative for withdrawals.
            total_deposited += amount
    except Exception as e:
        print(f"Error fetching GRVT transfers: {e}")

    print(f"\n---------------------------------------")
    print(f"TOTAL INVESTED:     ${total_deposited:,.2f}")
    print(f"CURRENT EQUITY:     ${total_equity:,.2f}")
    print(f"---------------------------------------")
    print(f"NET ALL-TIME PnL:   ${(total_equity - total_deposited):+,.2f}")
    print(f"---------------------------------------")
    print("\n💡 Conclusion: This is the real outcome.")
    print(f"If this is ~-$300, then /pnl is correct and Performance.md is wrong.")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(balance_audit())
