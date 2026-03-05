#!/usr/bin/env python3
"""
Fresh Audit Script - Pulls all transaction data from GRVT and Extended (X10) APIs
and generates a definitive PERFORMANCE.md with correct sign conventions.

GRVT Sign Conventions (per SESSION_SUMMARY.md):
- Funding: Negative = Profit (being paid), Positive = Cost (paying)
- Fees: Negative = Profit (maker rebate), Positive = Cost (taker fee)
- Realized PnL: Standard (positive = profit, negative = loss)

Extended (X10) Sign Conventions:
- realised_pnl: Already includes fees and funding, use directly
"""
import asyncio
import csv
import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient


async def fetch_grvt_fills(g_client, since_dt):
    """Fetch all GRVT fills since the given date."""
    since_ns = str(int(since_dt.timestamp() * 1000) * 1000000)
    fills = []
    seen_ids = set()
    next_cursor = None
    
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {
            "sub_account_id": g_client.auth.account_id,
            "limit": 1000,
            "start_time": since_ns,
        }
        if next_cursor:
            body["cursor"] = next_cursor
        
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        if not res:
            break
        for f in res:
            if f["trade_id"] not in seen_ids:
                seen_ids.add(f["trade_id"])
                fills.append(f)
        if len(res) < 1000:
            break
        # Check for 'next' key for pagination
        next_cursor = resp.get("next")
        if not next_cursor:
            break
    
    return fills


async def fetch_grvt_funding(g_client, since_dt):
    """Fetch all GRVT funding payments since the given date."""
    since_ns = str(int(since_dt.timestamp() * 1000) * 1000000)
    funding_items = []
    next_cursor = None
    
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        body = {
            "sub_account_id": g_client.auth.account_id,
            "limit": 1000,
            "start_time": since_ns,
        }
        if next_cursor:
            body["cursor"] = next_cursor
        
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        if not res:
            break
        funding_items.extend(res)
        if len(res) < 1000:
            break
        # Check for 'next' key for pagination
        next_cursor = resp.get("next")
        if not next_cursor:
            break
    
    return funding_items


async def fetch_ext_positions(e_client, since_dt):
    """Fetch all Extended position history since the given date."""
    since_ts = int(since_dt.timestamp() * 1000)
    positions = []
    cursor = None
    
    while True:
        resp = await e_client.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
        if not resp or not resp.data:
            break
        for p in resp.data:
            ts = int(getattr(p, 'closed_time', 0) or 0)
            if ts >= since_ts:
                positions.append(p)
        if len(resp.data) < 100:
            break
        cursor = getattr(resp, 'cursor', None) or getattr(resp, 'next_cursor', None)
        if not cursor:
            break
    
    return positions


def get_week_label(dt):
    """Get the week label for a given datetime."""
    windows = [
        ("Jan 14 - Jan 20", datetime(2026, 1, 14, tzinfo=timezone.utc), datetime(2026, 1, 20, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 21 - Jan 27", datetime(2026, 1, 21, tzinfo=timezone.utc), datetime(2026, 1, 27, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 28 - Feb 03", datetime(2026, 1, 28, tzinfo=timezone.utc), datetime(2026, 2, 3, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 04 - Feb 10", datetime(2026, 2, 4, tzinfo=timezone.utc), datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 11 - Feb 17", datetime(2026, 2, 11, tzinfo=timezone.utc), datetime(2026, 2, 17, 23, 59, 59, tzinfo=timezone.utc)),
    ]
    for label, start, end in windows:
        if start <= dt <= end:
            return label
    return "Other"


def save_to_csv(fills, funding, positions, filename="forensic_audit_fresh.csv"):
    """Save all data to a CSV file."""
    rows = []
    
    # Process GRVT Fills
    for f in fills:
        ts_ns = int(f["event_time"])
        ts = datetime.fromtimestamp(ts_ns / 1_000_000_000, tz=timezone.utc)
        # Extract asset from instrument (e.g., "LINEA_USDT_Perp" -> "LINEA")
        instrument = f.get("instrument", "")
        asset = instrument.replace("_USDT_Perp", "").replace("_PERP", "")
        rows.append({
            "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "Platform": "GRVT",
            "Asset": asset,
            "Type": "FILL",
            "Size": float(f.get("size", 0)),
            "Price": float(f.get("price", 0)),
            "Realized PnL": float(f.get("realized_pnl", 0) or 0),
            "Funding PnL": 0,
            "Fees": float(f.get("fee", 0) or 0),
        })
    
    # Process GRVT Funding
    for item in funding:
        ts_ns = int(item["event_time"])
        ts = datetime.fromtimestamp(ts_ns / 1_000_000_000, tz=timezone.utc)
        # Extract asset from instrument
        instrument = item.get("instrument", "")
        asset = instrument.replace("_USDT_Perp", "").replace("_PERP", "")
        rows.append({
            "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "Platform": "GRVT",
            "Asset": asset,
            "Type": "FUNDING",
            "Size": "",
            "Price": "",
            "Realized PnL": 0,
            "Funding PnL": float(item.get("amount", 0) or 0),
            "Fees": 0,
        })
    
    # Process EXT Positions
    for p in positions:
        ts = datetime.fromtimestamp(int(p.closed_time) / 1000, tz=timezone.utc)
        rows.append({
            "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "Platform": "EXT",
            "Asset": getattr(p, 'market', '').replace("-PERP", ""),
            "Type": "POSITION_CLOSE",
            "Size": float(getattr(p, 'size', 0) or 0),
            "Price": float(getattr(p, 'exit_price', 0) or 0),
            "Realized PnL": float(getattr(p, 'realised_pnl', 0) or 0),
            "Funding PnL": "N/A",
            "Fees": "INC",
        })
    
    # Sort by timestamp
    rows.sort(key=lambda x: x["Timestamp"])
    
    with open(filename, "w", newline="") as f:
        fieldnames = ["Timestamp", "Platform", "Asset", "Type", "Size", "Price", "Realized PnL", "Funding PnL", "Fees"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    
    print(f"✅ Saved {len(rows)} rows to {filename}")
    return rows


def calculate_pnl(rows):
    """Calculate PnL with correct sign conventions."""
    weeks = ["Jan 14 - Jan 20", "Jan 21 - Jan 27", "Jan 28 - Feb 03", "Feb 04 - Feb 10", "Feb 11 - Feb 17"]
    g_stats = {w: {"vol": 0.0, "rpnl": 0.0, "fund": 0.0, "fees": 0.0} for w in weeks}
    e_stats = {w: {"vol": 0.0, "rpnl": 0.0} for w in weeks}
    
    for row in rows:
        try:
            dt = datetime.strptime(row["Timestamp"], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
        except:
            continue
        
        w = get_week_label(dt)
        if w == "Other":
            continue
        
        if row["Platform"] == "GRVT":
            # Volume from fills only
            if row["Type"] == "FILL":
                try:
                    size = float(row["Size"])
                    price = float(row["Price"])
                    g_stats[w]["vol"] += size * price
                except:
                    pass
            
            # Realized PnL (standard convention)
            try:
                g_stats[w]["rpnl"] += float(row["Realized PnL"])
            except:
                pass
            
            # Funding (NEGATIVE = profit, so we negate it)
            try:
                fund = float(row["Funding PnL"])
                g_stats[w]["fund"] += fund  # Keep raw for display, negate in calculation
            except:
                pass
            
            # Fees (NEGATIVE = rebate, so we negate it)
            try:
                fee = float(row["Fees"])
                g_stats[w]["fees"] += fee  # Keep raw for display, negate in calculation
            except:
                pass
        else:
            # EXT
            if row["Type"] == "POSITION_CLOSE":
                try:
                    size = float(row["Size"])
                    price = float(row["Price"])
                    e_stats[w]["vol"] += size * price
                except:
                    pass
                try:
                    e_stats[w]["rpnl"] += float(row["Realized PnL"])
                except:
                    pass
    
    return g_stats, e_stats


def generate_performance_md(g_stats, e_stats):
    """Generate PERFORMANCE.md with correct calculations."""
    weeks = ["Jan 14 - Jan 20", "Jan 21 - Jan 27", "Jan 28 - Feb 03", "Feb 04 - Feb 10", "Feb 11 - Feb 17"]
    pts_labels = [0.10, 0.04, 0.30, 0.18, 0.52]
    e_pts_labels = [0.0, 0.0, 0.2, 2.2, 4.4]
    
    md = "# Weekly DEX Performance & Points Tracking (DEFINITIVE AUDIT)\n\n"
    md += "> [!IMPORTANT]\n"
    md += "> **Source of Truth**: This report is generated from fresh API data with correct sign conventions.\n\n"
    
    # GRVT Table
    md += "## GRVT Weekly Performance\n\n"
    md += "| Week (UTC) | Volume | Realized PnL | Net Funding | Net Fees | Total PnL | Net Cost | Points | Cost / Pt |\n"
    md += "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
    
    tg_vol = tg_pnl = tg_cost = 0.0
    for i, w in enumerate(weeks):
        s = g_stats[w]
        # CORRECT FORMULA: PnL = Realized - Funding - Fees
        # (because negative funding = profit, negative fees = rebate)
        total_pnl = s["rpnl"] - s["fund"] - s["fees"]
        cost = -total_pnl
        pts = pts_labels[i]
        cpp = abs(cost / pts) if pts > 0 else 0
        
        md += f"| {w} | ${s['vol']:,.2f} | ${s['rpnl']:+.2f} | ${s['fund']:+.2f} | ${s['fees']:+.2f} | **${total_pnl:+.2f}** | **${cost:+.2f}** | {pts} | **${cpp:,.2f}** |\n"
        tg_vol += s["vol"]
        tg_pnl += total_pnl
        tg_cost += cost
    
    md += f"| **TOTAL** | **${tg_vol:,.2f}** | | | | **${tg_pnl:+.2f}** | **${tg_cost:+.2f}** | **1.14** | **${abs(tg_cost/1.14):,.2f}** |\n\n"
    
    # EXT Table
    md += "## Extended Weekly Performance\n\n"
    md += "| Week (UTC) | Volume | Realized PnL | Net Cost | Points | Cost / Pt |\n"
    md += "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
    
    te_vol = te_pnl = te_cost = 0.0
    for i, w in enumerate(weeks):
        s = e_stats[w]
        cost = -s["rpnl"]
        pts = e_pts_labels[i]
        cpp = abs(cost / pts) if pts > 0 else 0
        
        md += f"| {w} | ${s['vol']:,.2f} | ${s['rpnl']:+.2f} | **${cost:+.2f}** | {pts} | **${cpp:,.2f}** |\n"
        te_vol += s["vol"]
        te_pnl += s["rpnl"]
        te_cost += cost
    
    md += f"| **TOTAL** | **${te_vol:,.2f}** | **${te_pnl:+.2f}** | **${te_cost:+.2f}** | **6.80** | **${abs(te_cost/6.80):,.2f}** |\n\n"
    
    # Summary
    combined_vol = tg_vol + te_vol
    combined_pnl = tg_pnl + te_pnl
    
    md += "## Summary Totals\n\n"
    md += "| Metric | Total Value (Audited) |\n"
    md += "| :--- | :--- |\n"
    md += f"| **Total Volume** | ${combined_vol:,.2f} |\n"
    md += f"| **GRAND TOTAL PNL** | **${combined_pnl:+.2f}** |\n"
    md += f"| **Total Points** | 7.94 |\n\n"
    
    md += "> [!IMPORTANT]\n"
    md += f"> **Absolute True All-Time PnL**: **${combined_pnl:+.2f}**\n"
    md += "> This report is generated from fresh API data with correct sign conventions.\n"
    
    with open("PERFORMANCE.md", "w") as f:
        f.write(md)
    
    print(f"✅ PERFORMANCE.md generated")
    print(f"\n=== SUMMARY ===")
    print(f"GRVT Total PnL: ${tg_pnl:+.2f}")
    print(f"EXT Total PnL: ${te_pnl:+.2f}")
    print(f"Combined PnL: ${combined_pnl:+.2f}")
    
    return combined_pnl


async def main():
    load_dotenv()
    
    print("=== FRESH AUDIT ===")
    print("Initializing clients...")
    
    g_client = GRVTClient(GRVTAuth())
    e_client = ExtendedClient(ExtendedAuth())
    
    since_dt = datetime(2026, 1, 14, tzinfo=timezone.utc)
    
    print(f"\nFetching data since {since_dt.date()}...")
    
    # Fetch all data
    print("  - Fetching GRVT fills...")
    fills = await fetch_grvt_fills(g_client, since_dt)
    print(f"    Found {len(fills)} fills")
    
    print("  - Fetching GRVT funding...")
    funding = await fetch_grvt_funding(g_client, since_dt)
    print(f"    Found {len(funding)} funding payments")
    
    print("  - Fetching EXT positions...")
    positions = await fetch_ext_positions(e_client, since_dt)
    print(f"    Found {len(positions)} position closes")
    
    # Save to CSV
    rows = save_to_csv(fills, funding, positions, "forensic_audit_fresh.csv")
    
    # Calculate PnL
    g_stats, e_stats = calculate_pnl(rows)
    
    # Generate report
    generate_performance_md(g_stats, e_stats)
    
    await g_client.close()
    await e_client.close()


if __name__ == "__main__":
    asyncio.run(main())
