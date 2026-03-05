#!/usr/bin/env python3
"""
Definitive PnL Audit - Reconciles CSV data with current balances.
Uses correct GRVT sign conventions:
- Funding: Negative = Profit (being paid), Positive = Cost (paying)
- Fees: Negative = Profit (maker rebate), Positive = Cost (taker fee)
- Realized PnL: Standard (positive = profit, negative = loss)
"""

import csv
import asyncio
from datetime import datetime, timezone
from collections import defaultdict
from pathlib import Path

# Sign convention from SESSION_SUMMARY.md:
# GRVT Funding: Negative = Profit, Positive = Cost
# GRVT Fees: Negative = Profit (rebate), Positive = Cost
# Calculation: Net_PnL = Realized_PnL - Funding - Fees
# (Because if funding is -10 (profit), we SUBTRACT -10 = +10 to PnL)
# (Because if fee is +0.10 (cost), we SUBTRACT +0.10 = -0.10 to PnL)

def parse_float(val):
    """Parse a float value, handling 'N/A' and empty strings."""
    if not val or val == 'N/A' or val == '':
        return 0.0
    try:
        return float(val)
    except ValueError:
        return 0.0

def load_csv_data(csv_path):
    """Load and parse the forensic audit CSV."""
    data = []
    with open(csv_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Parse values
            row['Timestamp'] = datetime.fromisoformat(row['Timestamp'].replace(' ', 'T'))
            row['Realized PnL'] = parse_float(row['Realized PnL'])
            row['Funding PnL'] = parse_float(row['Funding PnL'])
            row['Fees'] = parse_float(row['Fees'])
            row['Size'] = parse_float(row['Size'])
            row['Price'] = parse_float(row['Price'])
            data.append(row)
    return data

def get_week_key(dt):
    """Get week key (Monday date) for a datetime."""
    # Get the Monday of the week
    days_since_monday = dt.weekday()
    monday = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    from datetime import timedelta
    monday = monday - timedelta(days=days_since_monday)
    return monday.strftime("%Y-%m-%d")

def calculate_grvt_pnl(data):
    """Calculate GRVT PnL with correct sign conventions."""
    weekly_data = defaultdict(lambda: {
        'volume': 0.0,
        'realized_pnl': 0.0,
        'funding': 0.0,
        'fees': 0.0,
        'fills': 0,
        'funding_events': 0,
    })
    
    for row in data:
        if row['Platform'] != 'GRVT':
            continue
        
        week = get_week_key(row['Timestamp'])
        
        if row['Type'] == 'FILL':
            # Volume is size * price
            weekly_data[week]['volume'] += row['Size'] * row['Price']
            weekly_data[week]['fills'] += 1
            # Realized PnL - standard convention
            weekly_data[week]['realized_pnl'] += row['Realized PnL']
            # Fees - positive = cost, negative = rebate
            weekly_data[week]['fees'] += row['Fees']
        
        elif row['Type'] == 'FUNDING':
            # Funding - positive = cost (paying), negative = profit (receiving)
            weekly_data[week]['funding'] += row['Funding PnL']
            weekly_data[week]['funding_events'] += 1
    
    return weekly_data

def calculate_ext_pnl(data):
    """Calculate Extended PnL (realised_pnl already includes fees/funding)."""
    weekly_data = defaultdict(lambda: {
        'volume': 0.0,
        'realized_pnl': 0.0,
        'positions': 0,
    })
    
    for row in data:
        if row['Platform'] != 'EXT':
            continue
        
        week = get_week_key(row['Timestamp'])
        
        if row['Type'] == 'POSITION_CLOSE':
            weekly_data[week]['volume'] += row['Size'] * row['Price']
            weekly_data[week]['realized_pnl'] += row['Realized PnL']
            weekly_data[week]['positions'] += 1
    
    return weekly_data

def main():
    csv_path = Path(__file__).parent.parent / 'forensic_audit_master_v3.csv'
    
    print("=" * 70)
    print("DEFINITIVE PnL AUDIT")
    print("Using correct GRVT sign conventions")
    print("=" * 70)
    
    data = load_csv_data(csv_path)
    print(f"\nLoaded {len(data)} rows from {csv_path.name}")
    
    # Count by platform and type
    grvt_fills = sum(1 for r in data if r['Platform'] == 'GRVT' and r['Type'] == 'FILL')
    grvt_funding = sum(1 for r in data if r['Platform'] == 'GRVT' and r['Type'] == 'FUNDING')
    ext_positions = sum(1 for r in data if r['Platform'] == 'EXT' and r['Type'] == 'POSITION_CLOSE')
    print(f"  GRVT Fills: {grvt_fills}, Funding: {grvt_funding}")
    print(f"  EXT Position Closes: {ext_positions}")
    
    # Calculate GRVT PnL
    print("\n" + "=" * 70)
    print("GRVT WEEKLY BREAKDOWN")
    print("=" * 70)
    print(f"{'Week Starting':<15} {'Volume':>12} {'Realized':>10} {'Funding':>10} {'Fees':>10} {'Net PnL':>10}")
    print("-" * 70)
    
    grvt_weekly = calculate_grvt_pnl(data)
    grvt_totals = {'volume': 0.0, 'realized': 0.0, 'funding': 0.0, 'fees': 0.0, 'net_pnl': 0.0}
    
    for week in sorted(grvt_weekly.keys()):
        w = grvt_weekly[week]
        # Net PnL = Realized - Funding - Fees
        # (If funding is negative (profit), subtracting it adds to PnL)
        # (If fees is positive (cost), subtracting it reduces PnL)
        net_pnl = w['realized_pnl'] - w['funding'] - w['fees']
        
        print(f"{week:<15} ${w['volume']:>10,.2f} ${w['realized_pnl']:>8.2f} ${w['funding']:>8.2f} ${w['fees']:>8.2f} ${net_pnl:>8.2f}")
        
        grvt_totals['volume'] += w['volume']
        grvt_totals['realized'] += w['realized_pnl']
        grvt_totals['funding'] += w['funding']
        grvt_totals['fees'] += w['fees']
        grvt_totals['net_pnl'] += net_pnl
    
    print("-" * 70)
    grvt_net = grvt_totals['realized'] - grvt_totals['funding'] - grvt_totals['fees']
    print(f"{'GRVT TOTAL':<15} ${grvt_totals['volume']:>10,.2f} ${grvt_totals['realized']:>8.2f} ${grvt_totals['funding']:>8.2f} ${grvt_totals['fees']:>8.2f} ${grvt_net:>8.2f}")
    
    # Calculate EXT PnL
    print("\n" + "=" * 70)
    print("EXTENDED WEEKLY BREAKDOWN")
    print("=" * 70)
    print(f"{'Week Starting':<15} {'Volume':>12} {'Realized PnL':>12}")
    print("-" * 70)
    
    ext_weekly = calculate_ext_pnl(data)
    ext_totals = {'volume': 0.0, 'realized': 0.0}
    
    for week in sorted(ext_weekly.keys()):
        w = ext_weekly[week]
        print(f"{week:<15} ${w['volume']:>10,.2f} ${w['realized_pnl']:>10.2f}")
        ext_totals['volume'] += w['volume']
        ext_totals['realized'] += w['realized_pnl']
    
    print("-" * 70)
    print(f"{'EXT TOTAL':<15} ${ext_totals['volume']:>10,.2f} ${ext_totals['realized']:>10.2f}")
    
    # Combined Summary
    print("\n" + "=" * 70)
    print("COMBINED PnL SUMMARY")
    print("=" * 70)
    combined_pnl = grvt_net + ext_totals['realized']
    print(f"GRVT Net PnL:     ${grvt_net:>10.2f}")
    print(f"EXT Net PnL:      ${ext_totals['realized']:>10.2f}")
    print(f"COMBINED PnL:     ${combined_pnl:>10.2f}")
    
    # Balance reconciliation
    print("\n" + "=" * 70)
    print("BALANCE RECONCILIATION")
    print("=" * 70)
    print("Current Balances (from API):")
    print("  GRVT:  $1,450.19")
    print("  EXT:   $820.51")
    print("  TOTAL: $2,270.70")
    print()
    print("If Combined PnL is correct, starting balance should be:")
    starting_balance = 2270.70 - combined_pnl
    print(f"  Starting Balance = Current - PnL = ${starting_balance:.2f}")
    print()
    print("Alternatively, if starting balance was ~$2,524:")
    expected_pnl = 2270.70 - 2524
    print(f"  Expected PnL = Current - Starting = ${expected_pnl:.2f}")
    print(f"  Discrepancy = Calculated PnL - Expected PnL = ${combined_pnl - expected_pnl:.2f}")

if __name__ == "__main__":
    main()
