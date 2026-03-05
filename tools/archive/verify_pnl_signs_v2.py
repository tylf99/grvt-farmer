#!/usr/bin/env python3
"""
Verify GRVT Realized PnL Signs from Raw API Data - Using direct HTTP
"""
import asyncio
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient


async def fetch_all_grvt_fills(g_client, start_dt, end_dt):
    """Fetch all GRVT fills between start and end dates using time-based pagination."""
    all_fills = []
    seen_ids = set()
    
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
        
        oldest_ts = int(fills[-1]["event_time"]) // 1_000_000_000
        oldest_dt = datetime.fromtimestamp(oldest_ts, tz=timezone.utc)
        
        print(f"  Fetched {len(fills)} fills, {new_count} new. Oldest: {oldest_dt}")
        
        if oldest_dt <= start_dt:
            break
        
        current_end = oldest_dt - timedelta(seconds=1)
        
        if new_count == 0:
            break
    
    return all_fills


async def main():
    load_dotenv()
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    print("=" * 70)
    print("GRVT FILLS ANALYSIS - VERIFYING REALIZED PnL SIGNS")
    print("=" * 70)
    
    # Fetch all fills from Jan 14
    start_dt = datetime(2026, 1, 14, 0, 0, 0, tzinfo=timezone.utc)
    end_dt = datetime.now(timezone.utc)
    
    print(f"\nFetching fills from {start_dt} to {end_dt}...")
    fills = await fetch_all_grvt_fills(client, start_dt, end_dt)
    
    print(f"\nTotal fills fetched: {len(fills)}")
    
    # Analyze fills
    total_realized_pnl = 0.0
    total_fees = 0.0
    
    asset_pnl = {}
    
    for fill in fills:
        realized = float(fill.get('realized_pnl', 0)) if fill.get('realized_pnl') else 0.0
        fee = float(fill.get('fee', 0)) if fill.get('fee') else 0.0
        instrument = fill.get('instrument', 'UNKNOWN')
        asset = instrument.split('_')[0] if '_' in instrument else instrument
        
        total_realized_pnl += realized
        total_fees += fee
        
        if asset not in asset_pnl:
            asset_pnl[asset] = {'realized': 0.0, 'fees': 0.0, 'count': 0}
        
        asset_pnl[asset]['realized'] += realized
        asset_pnl[asset]['fees'] += fee
        asset_pnl[asset]['count'] += 1
    
    print("\n" + "=" * 70)
    print("REALIZED PnL BY ASSET")
    print("=" * 70)
    print(f"{'Asset':<10} {'Realized PnL':>15} {'Fees':>10} {'Count':>6}")
    print("-" * 70)
    
    for asset, data in sorted(asset_pnl.items(), key=lambda x: abs(x[1]['realized']), reverse=True):
        print(f"{asset:<10} ${data['realized']:>13.2f} ${data['fees']:>8.2f} {data['count']:>6}")
    
    print("-" * 70)
    print(f"{'TOTAL':<10} ${total_realized_pnl:>13.2f} ${total_fees:>8.2f}")
    
    print("\n" + "=" * 70)
    print("SIGN CONVENTION ANALYSIS")
    print("=" * 70)
    
    # Check a few specific fills to understand the sign convention
    print("\nSample fills with non-zero realized PnL:")
    sample_count = 0
    for fill in fills:
        realized = float(fill.get('realized_pnl', 0)) if fill.get('realized_pnl') else 0.0
        if abs(realized) > 0.1 and sample_count < 10:
            ts = int(fill.get('event_time', 0)) / 1e9
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            side = fill.get('taker_order_side', '?')
            print(f"  {dt}: {fill.get('instrument')} {side} size={fill.get('size')} price={fill.get('price')} realized={realized:+.2f} fee={float(fill.get('fee', 0)):+.4f}")
            sample_count += 1
    
    print("\n" + "=" * 70)
    print("INTERPRETATION")
    print("=" * 70)
    print(f"Total Realized PnL from API: ${total_realized_pnl:+.2f}")
    print(f"Total Fees from API: ${total_fees:+.2f}")
    print()
    print("If realized PnL is positive for profitable trades:")
    print(f"  Net PnL = Realized - Fees = ${total_realized_pnl - total_fees:+.2f}")
    print()
    print("If realized PnL sign is INVERTED (negative = profit):")
    print(f"  Net PnL = -Realized - Fees = ${-total_realized_pnl - total_fees:+.2f}")
    
    await client.close()


if __name__ == "__main__":
    asyncio.run(main())