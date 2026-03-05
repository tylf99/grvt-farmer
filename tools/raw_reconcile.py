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

async def perform_raw_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    audit_start_date = "2026-01-13"
    since_ts_ms = int(datetime.strptime(audit_start_date, "%Y-%m-%d").timestamp() * 1000)
    
    print(f"📊 --- RAW FORENSIC AUDIT SINCE {audit_start_date} ---")
    
    # --- GRVT EQUITY ---
    g_summary = await g_client.get_account_summary()
    g_equity = float(g_summary.get("total_equity") or 0)
    
    # --- EXT EQUITY ---
    e_bal = await e_client.get_balances()
    e_equity = float(e_bal.get("total_equity") or 0)

    g_deposits = []
    
    # --- GRVT DEPOSITS (Raw Post) ---
    try:
        # Use underlying _post to bypass Pydantic
        # /full/v1/deposit_history
        path = g_client.raw_client.td_rpc + "/full/v1/deposit_history"
        body = {"limit": 100}
        resp = await g_client.raw_client._post(True, path, body)
        if "result" in resp:
            for d in resp["result"]:
                ts = int(d.get("event_time", 0)) // 1000000
                if ts >= since_ts_ms:
                    dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                    g_deposits.append({"dt": dt, "amount": float(d.get("amount", 0))})
        
        # Transfers
        t_path = g_client.raw_client.td_rpc + "/full/v1/transfer_history"
        t_body = {"sub_account_id": g_auth.account_id, "limit": 100}
        t_resp = await g_client.raw_client._post(True, t_path, t_body)
        if "result" in t_resp:
            for t in t_resp["result"]:
                ts = int(t.get("event_time", 0)) // 1000000
                if ts >= since_ts_ms:
                    dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                    amt = float(t.get("amount", 0))
                    if amt > 0: g_deposits.append({"dt": dt, "amount": amt})
    except Exception as e:
        print(f"  ❌ GRVT Raw Error: {e}")

    # --- EXT DEPOSITS (Raw Get) ---
    e_deposits = []
    try:
        # Use underlying session
        session = await e_client.sdk_client.account.get_session()
        url = e_client.base_url + "/user/assetOperations?limit=100"
        headers = {"api-key": e_auth.api_key}
        resp = await session.get(url, headers=headers)
        data = await resp.json()
        if "data" in data and data["data"]:
            for op in data["data"]:
                ts = int(op.get("createdTime", 0))
                if ts >= since_ts_ms:
                    dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d %H:%M')
                    amt = float(op.get("amount", 0))
                    # Only count credits (deposits)
                    if amt > 0:
                        e_deposits.append({"dt": dt, "amount": amt})
    except Exception as e:
        print(f"  ❌ EXT Raw Error: {e}")

    # --- RESULTS ---
    print("\n--- DETAILED DEPOSIT LOG ---")
    all_d = []
    for d in g_deposits: all_d.append({"p": "GRVT", **d})
    for d in e_deposits: all_d.append({"p": "EXT ", **d})
    
    for d in sorted(all_d, key=lambda x: x['dt']):
        print(f"{d['p']} | {d['dt']} | ${d['amount']:>10.2f}")

    g_total_d = sum(d['amount'] for d in g_deposits)
    e_total_d = sum(d['amount'] for d in e_deposits)
    total_d = g_total_d + e_total_d
    total_equity = g_equity + e_equity
    
    print("\n" + "="*50)
    print(f"Audit Summary")
    print("-" * 50)
    print(f"Total Deposits:   ${total_d:,.2f}")
    print(f"Current Equity:   ${total_equity:,.2f}")
    print(f"Absolute PnL:     ${(total_equity - total_d):+,.2f}")
    print("="*50)

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(perform_raw_audit())
