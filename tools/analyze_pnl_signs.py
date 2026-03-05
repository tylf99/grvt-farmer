#!/usr/bin/env python3
"""Analyze PnL signs to debug the discrepancy."""
import csv

print('=== Feb 06 LINEA HEDGE ANALYSIS ===')
with open('forensic_audit_master_v3.csv', 'r') as f:
    reader = csv.DictReader(f)
    for row in reader:
        if '2026-02-06' in row['Timestamp'] and 'LINEA' in row['Asset']:
            ts = row['Timestamp']
            plat = row['Platform']
            typ = row['Type']
            rpnl = row['Realized PnL']
            fund = row['Funding PnL']
            fees = row['Fees']
            print(f"{ts} | {plat} | {typ} | RPnL: {rpnl} | Fund: {fund} | Fees: {fees}")

print()
print('=== CHECKING GRVT REALIZED PnL SIGNS (non-zero fills) ===')
with open('forensic_audit_master_v3.csv', 'r') as f:
    reader = csv.DictReader(f)
    count = 0
    for row in reader:
        if row['Platform'] == 'GRVT' and row['Type'] == 'FILL':
            rpnl = row['Realized PnL']
            if rpnl != '0.0' and rpnl != '0':
                ts = row['Timestamp']
                asset = row['Asset']
                size = row['Size']
                price = row['Price']
                fees = row['Fees']
                print(f"{ts} | {asset} | Size: {size} | Price: {price} | RPnL: {rpnl} | Fees: {fees}")
                count += 1
                if count >= 15:
                    break

print()
print('=== CHECKING GRVT FUNDING SIGNS ===')
with open('forensic_audit_master_v3.csv', 'r') as f:
    reader = csv.DictReader(f)
    count = 0
    for row in reader:
        if row['Platform'] == 'GRVT' and row['Type'] == 'FUNDING':
            ts = row['Timestamp']
            asset = row['Asset']
            fund = row['Funding PnL']
            print(f"{ts} | {asset} | Funding: {fund}")
            count += 1
            if count >= 20:
                break

print()
print('=== EXT POSITION CLOSES ===')
with open('forensic_audit_master_v3.csv', 'r') as f:
    reader = csv.DictReader(f)
    for row in reader:
        if row['Platform'] == 'EXT' and row['Type'] == 'POSITION_CLOSE':
            ts = row['Timestamp']
            asset = row['Asset']
            rpnl = row['Realized PnL']
            print(f"{ts} | {asset} | RPnL: {rpnl}")