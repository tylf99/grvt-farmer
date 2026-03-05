#!/usr/bin/env python3
"""
Comprehensive GRVT Fill Fetcher - Paginates through all historical fills.
"""
import asyncio
import csv
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient


async def fetch_all_grvt_fills(g_client, start_dt, end_dt):
    """Fetch all GRVT fills between start and end dates using time-based pagination."""
    all_fills = []
    seen_ids = set()
    
    # Start from the end and work backwards
    current_end = end_dt
    
    while current_end > start_dt:
        end_ns = str(int(current_end.timestamp() * 1000) * 1000000)
        
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {
            "sub_account_id": g_client.auth.account_id,
            "limit": 1000,
            "end_time": end_ns,
        }
        
        resp = await g_client.raw_client._post(True, path, body)
        fills = resp.get("result", [])
        
        if not fills:
            break
        
        new_count = 0
        for f in fills:
            if f["trade_id"] not in seen_ids:
                seen_ids.add(f["trade_id"])
                all_fills.append(f)
                new_count += 1
        
        # Get the oldest fill's timestamp
        oldest_ts = int(fills[-1]["event_time"]) // 1_000_000_000
        oldest_dt = datetime.fromtimestamp(oldest_ts, tz=timezone.utc)
        
        print(f"  Fetched {len(fills)} fills, {new_count} new. Oldest: {oldest_dt}")
        
        if oldest_dt <= start_dt:
            break
        
        # Move the end time back
        current_end = oldest_dt - timedelta(seconds=1)
        
        # Safety check
        if new_count == 0:
            print("  No new fills, stopping...")
            break
    
    return all_fills


async def fetch_all_grvt_funding(g_client, start_dt):
    """Fetch all GRVT funding payments."""
    since_ns = str(int(start_dt.timestamp() * 1000) * 1000000)
    all_funding = []
    cursor = None
    
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        body = {
            "sub_account_id": g_client.auth.account_id,
            "limit": 1000,
            "start_time": since_ns,
        }
        if cursor:
            body["cursor"] = cursor
        
        resp = await g_client.raw_client._post(True, path, body)
        funding = resp.get("result", [])
        
        if not funding:
            break
        
        all_funding.extend(funding)
        print(f"  Fetched {len(funding)} funding payments. Total: {len(all_funding)}")
        
        if len(funding) < 1000:
            break
        
        cursor = resp.get("cursor") or resp.get("next")
        if not cursor:
            break
    
    return all_funding


async def fetch_all_ext_positions(e_client, start_dt):
    """Fetch all Extended position history."""
    since_ts = int(start_dt.timestamp() * 1000)
    all_positions = []
    cursor = None
    
    while True:
        resp = await e_client.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
        if not resp or not resp.data:
            break
        
        for p in resp.data:
            ts = int(getattr(p, 'closed_time', 0) or 0)
            if ts >= since_ts:
                all_positions.append(p)
        
        print(f"  Fetched {len(resp.data)} positions. Total in range: {len(all_positions)}")
        
        if len(resp.data) < 100:
            break
        
        cursor = getattr(resp, 'cursor', None) or getattr(resp, 'next_cursor', None)
        if not cursor:
            break
    
    return all_positions


def save_to_csv(fills, funding, positions, filename="forensic_audit_complete.csv"):
    """Save all data to CSV."""
    rows = []
    
    # Process GRVT Fills
    for f in fills:
        ts_ns = int(f["event_time"])
        ts = datetime.fromtimestamp(ts_ns / 1_000_000_000, tz=timezone.utc)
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
        market = getattr(p, 'market', '')
        asset = market.replace("-PERP", "").replace("_USDT_Perp", "")
        rows.append({
            "Timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "Platform": "EXT",
            "Asset": asset,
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


async def main():
    load_dotenv()
    
    print("=== COMPREHENSIVE GRVT AUDIT ===")
    print("Initializing clients...")
    
    g_client = GRVTClient(GRVTAuth())
    e_client = ExtendedClient(ExtendedAuth())
    
    start_dt = datetime(2026, 1, 14, tzinfo=timezone.utc)
    end_dt = datetime.now(timezone.utc)
    
    print(f"\nFetching all data from {start_dt.date()} to {end_dt.date()}...")
    
    print("\n1. Fetching GRVT fills (paginating backwards)...")
    fills = await fetch_all_grvt_fills(g_client, start_dt, end_dt)
    print(f"   Total fills: {len(fills)}")
    
    print("\n2. Fetching GRVT funding...")
    funding = await fetch_all_grvt_funding(g_client, start_dt)
    print(f"   Total funding payments: {len(funding)}")
    
    print("\n3. Fetching EXT positions...")
    positions = await fetch_all_ext_positions(e_client, start_dt)
    print(f"   Total positions: {len(positions)}")
    
    # Save to CSV
    rows = save_to_csv(fills, funding, positions, "forensic_audit_complete.csv")
    
    # Calculate totals
    grvt_rpnl = sum(float(f.get("realized_pnl", 0) or 0) for f in fills)
    grvt_fund = sum(float(item.get("amount", 0) or 0) for item in funding)
    grvt_fees = sum(float(f.get("fee", 0) or 0) for f in fills)
    ext_rpnl = sum(float(getattr(p, 'realised_pnl', 0) or 0) for p in positions)
    
    print("\n=== RAW TOTALS ===")
    print(f"GRVT Realized PnL: ${grvt_rpnl:+.2f}")
    print(f"GRVT Funding (raw): ${grvt_fund:+.2f}")
    print(f"GRVT Fees (raw): ${grvt_fees:+.2f}")
    print(f"EXT Realized PnL: ${ext_rpnl:+.2f}")
    
    # Apply sign corrections
    grvt_total = grvt_rpnl - grvt_fund - grvt_fees
    combined = grvt_total + ext_rpnl
    
    print("\n=== WITH SIGN CORRECTIONS ===")
    print(f"GRVT Total PnL: ${grvt_total:+.2f}")
    print(f"EXT Total PnL: ${ext_rpnl:+.2f}")
    print(f"Combined PnL: ${combined:+.2f}")
    
    await g_client.close()
    await e_client.close()


if __name__ == "__main__":
    asyncio.run(main())
