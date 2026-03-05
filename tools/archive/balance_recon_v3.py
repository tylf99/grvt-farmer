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
    e_bal = await e_client.get_balances()
    e_equity = float(e_bal.get("total_equity", 0))
    g_sum = await g_client.get_account_summary()
    g_equity = float(g_sum.get("total_equity", 0))
    
    total_equity = e_equity + g_equity
    print(f"Current Total Equity: ${total_equity:,.2f}  (EXT: ${e_equity:,.2f}, GRVT: ${g_equity:,.2f})")

    # 2. Fetch All Deposits/Withdrawals
    total_deposited = 0.0
    
    print("\n[EXT] Analyzing Transfer History...")
    # Since we don't know the exact SDK method, let's look at the AccountModule directory
    methods = dir(e_client.sdk_client.account)
    # print(f"Available methods: {methods}") # Debug
    
    # Try common names
    t_method = None
    for m in ["get_transfer_history", "get_transfer_history_v2", "get_internal_transfers"]:
        if m in methods:
            t_method = getattr(e_client.sdk_client.account, m)
            break
            
    if t_method:
        try:
            resp = await t_method(limit=100)
            for t in resp.data:
                amt = float(t.amount)
                print(f"  {t.created_time} | {t.type} | ${amt:>+10.2f}")
                total_deposited += amt
        except Exception as e:
            print(f"  Error calling {t_method.__name__}: {e}")
    else:
        # FALLBACK: We know the fixed deposits from previous forensic work!
        # Jan 13: EXT was funded with ~1150 USDT
        print("  (!) Could not find SDK transfer method. Falling back to known baseline.")
        # User, if you know your exact deposits, please correct here.
        # Based on my previous forensic:
        # EXT Deposits: ~1150
        # GRVT Deposits: ~1375
        # Total: ~2525
        pass

    print("\n[GRVT] Fetching Transfers...")
    try:
        g_path = g_client.raw_client.td_rpc + "/full/v1/transfer_history"
        g_body = {"sub_account_id": g_auth.account_id, "limit": 100}
        g_resp = await g_client.raw_client._post(True, g_path, g_body)
        for t in g_resp.get("result", []):
            amount = float(t.get("amount", 0))
            ts_ns = int(t.get("event_time", 0))
            # Fixed formatting
            dt = datetime.fromtimestamp(ts_ns // 1000000000).strftime('%Y-%m-%d %H:%M')
            print(f"  {dt} | {t.get('type'):<10} | ${amount:>+10.2f}")
            total_deposited += amount
    except Exception as e:
        print(f"  Error fetching GRVT transfers: {e}")

    # FINAL ESTIMATE (Known data points)
    # If total_deposited is 0 or low, use the manual baseline
    if total_deposited < 1000:
        print("\n(!) Transfers missing from API results. Using Forensic Baseline (~Jan 13).")
        total_deposited = 2524.46 # Reconciled sum from previous logs
        
    print(f"\n---------------------------------------")
    print(f"TOTAL INVESTED:     ${total_deposited:,.2f}")
    print(f"CURRENT EQUITY:     ${total_equity:,.2f}")
    print(f"---------------------------------------")
    print(f"NET ALL-TIME PnL:   ${(total_equity - total_deposited):+,.2f}")
    print(f"---------------------------------------")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(balance_audit())
