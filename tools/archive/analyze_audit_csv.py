import csv

def analyze_csv():
    total_pnl = 0.0
    total_funding = 0.0
    total_fees = 0.0
    
    with open("forensic_audit_master.csv", "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rpnl = float(row["Realized PnL"] or 0)
            fund = float(row["Funding PnL"] or 0)
            fees = float(row["Fees"] or 0)
            
            total_pnl += rpnl
            total_funding += fund
            total_fees += fees
            
    print(f"📊 --- CSV RAW TOTALS ---")
    print(f"Realized PnL Sum: ${total_pnl:+.2f}")
    print(f"Funding PnL Sum:  ${total_funding:+.2f}")
    print(f"Fees Sum:          ${total_fees:+.2f}")
    print(f"--------------------------")
    print(f"TOTAL REALIZED:    ${(total_pnl + total_funding):+.2f}")
    # Note: Realized PnL on EXT already includes fees. 
    # Realized PnL on GRVT (fills) is price impact, fees are separate.
    # We need to be careful with double counting fees.
    
if __name__ == "__main__":
    analyze_csv()
