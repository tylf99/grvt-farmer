import csv
from datetime import datetime, timedelta

def get_week_label(dt):
    # Standardize to Mon-Sun or similar. 
    # Let's use the same windows as before for consistency.
    windows = [
        ("Jan 14 - Jan 20", datetime(2026, 1, 14), datetime(2026, 1, 20, 23, 59)),
        ("Jan 21 - Jan 27", datetime(2026, 1, 21), datetime(2026, 1, 27, 23, 59)),
        ("Jan 28 - Feb 03", datetime(2026, 1, 28), datetime(2026, 2, 3, 23, 59)),
        ("Feb 04 - Feb 10", datetime(2026, 2, 4), datetime(2026, 2, 10, 23, 59)),
        ("Feb 11 - Feb 17", datetime(2026, 2, 11), datetime(2026, 2, 17, 23, 59)),
    ]
    for label, start, end in windows:
        if start <= dt <= end:
            return label
    return "Other"

def analyze_split_weekly():
    # platform -> week -> stats
    stats = {
        "GRVT": {},
        "EXT": {}
    }
    
    with open("forensic_audit_master_v2.csv", "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dt = datetime.strptime(row["Timestamp"], '%Y-%m-%d %H:%M:%S')
            week = get_week_label(dt)
            plat = row["Platform"]
            
            if week not in stats[plat]:
                stats[plat][week] = {"vol": 0.0, "pnl": 0.0, "fund": 0.0, "fees": 0.0}
            
            # Volume only for fills/positions
            if row["Type"] in ["FILL", "POSITION_CLOSE"]:
                size = float(row["Size"] or 0)
                price = float(row["Price"] or 0)
                # For EXT, vol is open + close. CSV has exit price and size. 
                # We simplified vol to size * price for this audit.
                stats[plat][week]["vol"] += size * price
                
            stats[plat][week]["pnl"] += float(row["Realized PnL"] or 0)
            stats[plat][week]["fund"] += float(row["Funding PnL"] or 0)
            stats[plat][week]["fees"] += float(row["Fees"] or 0)

    for plat in ["GRVT", "EXT"]:
        print(f"\n[{plat} WEEKLY]")
        # Sort weeks
        for week in ["Jan 14 - Jan 20", "Jan 21 - Jan 27", "Jan 28 - Feb 03", "Feb 04 - Feb 10", "Feb 11 - Feb 17"]:
            s = stats[plat].get(week, {"vol": 0.0, "pnl": 0.0, "fund": 0.0, "fees": 0.0})
            net = s["pnl"] + s["fund"]
            print(f"{week} | Vol: ${s['vol']:,.2f} | PnL: ${s['pnl']:+.2f} | Fund: ${s['fund']:+.2f} | Net: ${net:+.2f}")

if __name__ == "__main__":
    analyze_split_weekly()
