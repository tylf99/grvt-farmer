import csv

def analyze_csv_split():
    stats = {
        "GRVT": {"pnl": 0.0, "fund": 0.0, "fees": 0.0},
        "EXT": {"pnl": 0.0, "fund": 0.0, "fees": 0.0}
    }
    
    with open("forensic_audit_master.csv", "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            plat = row["Platform"]
            rpnl = float(row["Realized PnL"] or 0)
            fund = float(row["Funding PnL"] or 0)
            fees = float(row["Fees"] or 0)
            
            stats[plat]["pnl"] += rpnl
            stats[plat]["fund"] += fund
            stats[plat]["fees"] += fees
            
    print(f"📊 --- CSV SPLIT TOTALS ---")
    for plat, s in stats.items():
        print(f"[{plat}]")
        print(f"  Realized PnL: ${s['pnl']:+.2f}")
        print(f"  Funding PnL:  ${s['fund']:+.2f}")
        print(f"  Fees Sum:      ${s['fees']:+.2f}")
        print(f"  NET {plat}:      ${(s['pnl'] + s['fund']):+.2f}")
    
    combined = (stats["GRVT"]["pnl"] + stats["GRVT"]["fund"]) + (stats["EXT"]["pnl"] + stats["EXT"]["fund"])
    print(f"--------------------------")
    print(f"COMBINED NET:      ${combined:+.2f}")
    
if __name__ == "__main__":
    analyze_csv_split()
