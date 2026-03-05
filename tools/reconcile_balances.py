import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types
from datetime import datetime

async def perform_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    audit_start_date = "2026-01-13"
    since_ts_ms = int(datetime.strptime(audit_start_date, "%Y-%m-%d").timestamp() * 1000)
    
    print(f"📊 --- FINAL FORENSIC AUDIT SINCE {audit_start_date} ---")
    
    # --- GRVT AUDIT ---
    print("\n[GRVT] Fetching Data...")
    g_summary = await g_client.get_account_summary()
    g_equity = float(g_summary.get("total_equity") or 0)
    
    g_deposits_list = []
    g_withdraw_list = []
    
    try:
        # 1. Deposits
        # ApiDepositHistoryRequest requires currency: list[str]
        d_req = types.ApiDepositHistoryRequest(currency=[], limit=100)
        d_resp = await g_client.raw_client.deposit_history_v1(d_req)
        if hasattr(d_resp, "result") and d_resp.result:
            for d in d_resp.result:
                ts = int(d.event_time) // 1000000
                dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                if ts >= since_ts_ms:
                    amt = float(d.amount or 0)
                    g_deposits_list.append({"dt": dt, "amount": amt})
        
        # 2. Transfers
        t_req = types.ApiTransferHistoryRequest(currency=[], limit=100)
        t_resp = await g_client.raw_client.transfer_history_v1(t_req)
        if hasattr(t_resp, "result") and t_resp.result:
            for t in t_resp.result:
                ts = int(t.event_time) // 1000000
                dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                if ts >= since_ts_ms:
                    amt = float(t.amount or 0)
                    if amt > 0:
                        g_deposits_list.append({"dt": dt, "amount": amt})
                    else:
                        g_withdraw_list.append({"dt": dt, "amount": abs(amt)})
    except Exception as e:
        print(f"  ❌ GRVT Audit Error: {e}")

    # --- EXT AUDIT ---
    print("[EXT] Fetching Data...")
    e_bal = await e_client.get_balances()
    e_equity = float(e_bal.get("total_equity") or 0)
    
    e_deposits_list = []
    e_withdraw_list = []
    
    try:
        # Asset Operations is the "Audit Log" for X10
        ops_resp = await e_client.sdk_client.account.asset_operations(limit=100)
        if hasattr(ops_resp, "data") and ops_resp.data:
            for op in ops_resp.data:
                ts = int(getattr(op, 'created_time', 0))
                dt = datetime.fromtimestamp(ts / 1000, tz=None).strftime('%Y-%m-%d %H:%M')
                if ts >= since_ts_ms:
                    amt = float(getattr(op, 'amount', 0))
                    op_type = getattr(op, 'type', '')
                    # DEPOSIT, WITHDRAWAL, INTERNAL_TRANSFER
                    if amt > 0:
                        e_deposits_list.append({"dt": dt, "amount": amt, "type": str(op_type)})
                    else:
                        e_withdraw_list.append({"dt": dt, "amount": abs(amt), "type": str(op_type)})
    except Exception as e:
        print(f"  ❌ EXT Audit Error: {e}")

    # --- DETAILED OUTPUT ---
    print("\n--- DEPOSIT HISTORY (Detailed) ---")
    print(f"{'Platform':<10} | {'Date':<20} | {'Amount':>10}")
    print("-" * 45)
    for d in sorted(g_deposits_list, key=lambda x: x['dt']):
        print(f"{'GRVT':<10} | {d['dt']:<20} | {d['amount']:>10.2f}")
    for d in sorted(e_deposits_list, key=lambda x: x['dt']):
        print(f"{'EXT':<10} | {d['dt']:<20} | {d['amount']:>10.2f}")
    
    print("\n--- WITHDRAWAL HISTORY (Detailed) ---")
    for w in sorted(g_withdraw_list, key=lambda x: x['dt']):
        print(f"{'GRVT':<10} | {w['dt']:<20} | {w['amount']:>10.2f}")
    for w in sorted(e_withdraw_list, key=lambda x: x['dt']):
        print(f"{'EXT':<10} | {w['dt']:<20} | {w['amount']:>10.2f}")

    # --- FINAL RECONCILIATION ---
    g_dep_sum = sum(d['amount'] for d in g_deposits_list)
    e_dep_sum = sum(d['amount'] for d in e_deposits_list)
    g_wth_sum = sum(w['amount'] for w in g_withdraw_list)
    e_wth_sum = sum(w['amount'] for w in e_withdraw_list)
    
    total_equity = g_equity + e_equity
    total_deposits = g_dep_sum + e_dep_sum
    total_withdrawals = g_wth_sum + e_wth_sum
    net_invested = total_deposits - total_withdrawals
    
    abs_pnl = total_equity - net_invested
    
    print("\n" + "="*50)
    print(f"{'Reconciliation Summary':^50}")
    print("="*50)
    print(f"Total Deposits:    ${total_deposits:>10.2f}")
    print(f"Total Withdraws:   ${total_withdrawals:>10.2f}")
    print(f"Net Invested:      ${net_invested:>10.2f}")
    print("-" * 50)
    print(f"Current Equity:    ${total_equity:>10.2f}")
    print(f"Absolute PnL:      ${abs_pnl:>+10.2f}")
    print("="*50)

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(perform_audit())
