import asyncio
import csv
import os
from datetime import datetime
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types

async def export_to_csv():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    # Absolute baseline: Jan 13 (Start of project)
    since_ts = int(datetime(2026, 1, 13).timestamp() * 1000)
    since_ns = str(since_ts * 1000000)
    
    rows = []
    
    print("📥 Fetching GRVT Fills (Multi-Buffer Scan)...")
    seen_trade_ids = set()
    
    # 1. Recent Buffer (Active)
    try:
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 1000}
        resp = await g_client.raw_client._post(True, path, body)
        fills = resp.get("result", [])
        print(f"  Found {len(fills)} fills in recent buffer.")
        for f in fills:
            if f["trade_id"] not in seen_trade_ids:
                seen_trade_ids.add(f["trade_id"])
                ts_ms = int(f.get("event_time", 0)) // 1000000
                dt = datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
                rows.append({
                    "Timestamp": dt, "Platform": "GRVT", "Asset": f.get("instrument", "").split("_")[0],
                    "Type": "FILL", "Action": f.get("side", ""), "Size": f.get("size", ""),
                    "Price": f.get("price", ""), "Realized PnL": f.get("realized_pnl", ""),
                    "Funding PnL": "0", "Fees": f.get("fee", ""), "Info": f"ID:{f.get('trade_id')}"
                })
    except Exception as e:
        print(f"  Error fetching recent fills: {e}")

    # 2. Historical Buffer (Start from Baseline)
    try:
        cursor = None
        while True:
            path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
            body = {"sub_account_id": g_auth.account_id, "limit": 1000, "start_time": since_ns, "cursor": cursor}
            resp = await g_client.raw_client._post(True, path, body)
            fills = resp.get("result", [])
            print(f"  Found {len(fills)} fills in historical window...")
            for f in fills:
                if f["trade_id"] not in seen_trade_ids:
                    seen_trade_ids.add(f["trade_id"])
                    ts_ms = int(f.get("event_time", 0)) // 1000000
                    dt = datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
                    rows.append({
                        "Timestamp": dt, "Platform": "GRVT", "Asset": f.get("instrument", "").split("_")[0],
                        "Type": "FILL", "Action": f.get("side", ""), "Size": f.get("size", ""),
                        "Price": f.get("price", ""), "Realized PnL": f.get("realized_pnl", ""),
                        "Funding PnL": "0", "Fees": f.get("fee", ""), "Info": f"ID:{f.get('trade_id')}"
                    })
            if len(fills) < 1000: break
            cursor = resp.get("cursor")
            if not cursor: break
    except Exception as e:
        print(f"  Error fetching historical fills: {e}")

    print("📥 Fetching GRVT Funding...")
    try:
        cursor = None
        while True:
            path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
            body = {"sub_account_id": g_auth.account_id, "limit": 1000, "start_time": since_ns, "cursor": cursor}
            resp = await g_client.raw_client._post(True, path, body)
            items = resp.get("result", [])
            for item in items:
                ts_ms = int(item.get("event_time", 0)) // 1000000
                dt = datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
                raw_amt = float(item.get("amount", 0))
                rows.append({
                    "Timestamp": dt, "Platform": "GRVT", "Asset": item.get("instrument", "").split("_")[0],
                    "Type": "FUNDING", "Action": "CREDIT" if raw_amt < 0 else "DEBIT",
                    "Size": "", "Price": "", "Realized PnL": "0", "Funding PnL": str(-raw_amt),
                    "Fees": "0", "Info": f"Idx:{item.get('funding_index')}"
                })
            if len(items) < 1000: break
            cursor = resp.get("cursor")
            if not cursor: break
    except Exception as e:
        print(f"  Error fetching funding: {e}")

    print("📥 Fetching EXT Positions...")
    try:
        cursor = None
        while True:
            resp = await e_client.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
            if not resp or not resp.data: break
            for p in resp.data:
                closed_time = int(getattr(p, 'closed_time', 0) or 0)
                if closed_time < since_ts: continue
                dt = datetime.fromtimestamp(closed_time / 1000).strftime('%Y-%m-%d %H:%M:%S')
                bd = getattr(p, 'realised_pnl_breakdown', None)
                fees = 0.0
                funding = 0.0
                if bd:
                    fees = abs(float(bd.open_fees or 0)) + abs(float(bd.close_fees or 0))
                    funding = float(bd.funding_fees or 0)
                rows.append({
                    "Timestamp": dt, "Platform": "EXT", "Asset": p.market.split("-")[0],
                    "Type": "POSITION_CLOSE", "Action": p.side, "Size": p.size, "Price": p.exit_price,
                    "Realized PnL": p.realised_pnl, "Funding PnL": str(funding), "Fees": str(fees), "Info": f"ID:{p.id}"
                })
            if len(resp.data) < 100: break
            cursor = getattr(resp, 'cursor', None) or getattr(resp, 'next_cursor', None)
            if not cursor: break
    except Exception as e:
        print(f"  Error fetching EXT: {e}")

    rows.sort(key=lambda x: x["Timestamp"])
    filename = "forensic_audit_master_v2.csv"
    with open(filename, "w", newline='') as f:
        writer = csv.DictWriter(f, fieldnames=["Timestamp", "Platform", "Asset", "Type", "Action", "Size", "Price", "Realized PnL", "Funding PnL", "Fees", "Info"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"✅ Export complete: {filename} ({len(rows)} rows)")
    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(export_to_csv())
