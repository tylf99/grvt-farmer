#!/usr/bin/env python3
"""Compare v2 and v3 CSV files to find the discrepancy."""
import csv

print('=== v2 CSV GRVT FILLs with non-zero PnL ===')
v2_total = 0
v2_rows = []
with open('forensic_audit_master_v2.csv', 'r') as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row['Platform'] == 'GRVT' and row['Type'] == 'FILL':
            rpnl = row['Realized PnL']
            if rpnl and rpnl not in ['0.0', '0', '']:
                val = float(rpnl)
                v2_total += val
                v2_rows.append((row['Timestamp'], row['Asset'], val))
                
for ts, asset, val in v2_rows:
    print(f"{ts} | {asset} | RPnL: {val:+.2f}")
print(f'\nv2 Total: {v2_total:+.2f}')

print('\n=== v3 CSV GRVT FILLs with non-zero PnL ===')
v3_total = 0
v3_rows = []
with open('forensic_audit_master_v3.csv', 'r') as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row['Platform'] == 'GRVT' and row['Type'] == 'FILL':
            rpnl = row['Realized PnL']
            if rpnl and rpnl not in ['0.0', '0', '']:
                val = float(rpnl)
                v3_total += val
                v3_rows.append((row['Timestamp'], row['Asset'], val))

for ts, asset, val in v3_rows:
    print(f"{ts} | {asset} | RPnL: {val:+.2f}")
print(f'\nv3 Total: {v3_total:+.2f}')

print(f'\n=== DIFFERENCE ===')
print(f'v3 - v2 = {v3_total - v2_total:+.2f}')

# Find rows in v3 not in v2
print('\n=== Rows in v3 NOT in v2 ===')
v2_keys = set((r[0], r[1], r[2]) for r in v2_rows)
for r in v3_rows:
    if (r[0], r[1], r[2]) not in v2_keys:
        print(f"{r[0]} | {r[1]} | RPnL: {r[2]:+.2f}")
