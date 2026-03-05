#!/usr/bin/env python3
"""
Verify GRVT Realized PnL Signs from Raw API Data
"""
import asyncio
from datetime import datetime, timezone
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from pysdk import grvt_raw_types as types


async def main():
    load_dotenv()
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    print("=" * 70)
    print("GRVT FILLS ANALYSIS - VERIFYING REALIZED PnL SIGNS")
    print("=" * 70)
    
    # Fetch all fills using time-based pagination
    jan_14_ns = int(datetime(2026, 1, 14, 0, 0, 0, tzinfo=timezone.utc).timestamp() * 1e9)
    
    all_fills = []
    end_time = None
    
    while True:
        try:
            req = types.ApiFillsHistoryRequest(
                start_time=str(jan_14_ns),
                limit=100,
            )
            if end_time:
                req.end_time = str(end_time)
            
            resp = await client.raw_client.fills_history_v1(req)
            
            if isinstance(resp, types.ApiFillsHistoryResponse):
                if not resp.result:
                    break
                
                all_fills.extend(resp.result)
                
                # Get the earliest timestamp for next page
                if resp.next:
                    end_time = int(resp.result[-1].event_time) - 1
                else:
                    break
            else:
                print(f"Error: {resp}")
                break
        except Exception as e:
            print(f"Error: {e}")
            break
    
    print(f"\nFetched {len(all_fills)} fills")
    
    # Analyze fills
    total_realized_pnl = 0.0
    total_fees = 0.0
    
    # Group by asset
    asset_pnl = {}
    
    for fill in all_fills:
        realized = float(fill.realized_pnl) if fill.realized_pnl else 0.0
        fee = float(fill.fee) if fill.fee else 0.0
        asset = fill.instrument.split('_')[0] if '_' in fill.instrument else fill.instrument
        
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
    for fill in all_fills:
        realized = float(fill.realized_pnl) if fill.realized_pnl else 0.0
        if abs(realized) > 0.1 and sample_count < 10:
            ts = int(fill.event_time) / 1e9
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            side = fill.taker_order_side if hasattr(fill, 'taker_order_side') else '?'
            print(f"  {dt}: {fill.instrument} {side} size={fill.size} price={fill.price} realized={realized:+.2f} fee={float(fill.fee):+.4f}")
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