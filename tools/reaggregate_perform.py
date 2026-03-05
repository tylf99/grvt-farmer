import csv
from datetime import datetime, timezone, timedelta

def get_grvt_week(dt):
    # GRVT: Wednesday to Tuesday
    windows = [
        ("Jan 14 - Jan 20", datetime(2026, 1, 14, tzinfo=timezone.utc), datetime(2026, 1, 20, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 21 - Jan 27", datetime(2026, 1, 21, tzinfo=timezone.utc), datetime(2026, 1, 27, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 28 - Feb 03", datetime(2026, 1, 28, tzinfo=timezone.utc), datetime(2026, 2, 3, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 04 - Feb 10", datetime(2026, 2, 4, tzinfo=timezone.utc), datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 11 - Feb 17", datetime(2026, 2, 11, tzinfo=timezone.utc), datetime(2026, 2, 17, 23, 59, 59, tzinfo=timezone.utc)),
    ]
    for label, start, end in windows:
        if start <= dt <= end: return label
    return "Other"

def get_ext_week(dt):
    # EXT: Tuesday to Monday
    windows = [
        ("Jan 13 - Jan 19", datetime(2026, 1, 13, tzinfo=timezone.utc), datetime(2026, 1, 19, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 20 - Jan 26", datetime(2026, 1, 20, tzinfo=timezone.utc), datetime(2026, 1, 26, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 27 - Feb 02", datetime(2026, 1, 27, tzinfo=timezone.utc), datetime(2026, 2, 2, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 03 - Feb 09", datetime(2026, 2, 3, tzinfo=timezone.utc), datetime(2026, 2, 9, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 10 - Feb 16", datetime(2026, 2, 10, tzinfo=timezone.utc), datetime(2026, 2, 16, 23, 59, 59, tzinfo=timezone.utc)),
    ]
    for label, start, end in windows:
        if start <= dt <= end: return label
    return "Other"

def reaggregate():
    g_weeks = ["Jan 14 - Jan 20", "Jan 21 - Jan 27", "Jan 28 - Feb 03", "Feb 04 - Feb 10", "Feb 11 - Feb 17"]
    e_weeks = ["Jan 13 - Jan 19", "Jan 20 - Jan 26", "Jan 27 - Feb 02", "Feb 03 - Feb 09", "Feb 10 - Feb 16"]
    
    g_stats = {w: {"vol": 0.0, "pnl": 0.0, "fund": 0.0, "fees": 0.0} for w in g_weeks}
    e_stats = {w: {"vol": 0.0, "pnl": 0.0} for w in e_weeks}

    with open("forensic_audit_master_v3.csv", "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dt = datetime.strptime(row["Timestamp"], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
            plat = row["Platform"]
            def sf(val): 
                if not val or val in ["N/A", "INC"]: return 0.0
                return float(val)

            if plat == "GRVT":
                w = get_grvt_week(dt)
                if w == "Other": continue
                if row["Type"] == "FILL":
                    g_stats[w]["vol"] += sf(row["Size"]) * sf(row["Price"])
                g_stats[w]["pnl"] += sf(row["Realized PnL"])
                g_stats[w]["fund"] += sf(row["Funding PnL"]) 
                g_stats[w]["fees"] += sf(row["Fees"])
            else:
                w = get_ext_week(dt)
                if w == "Other": continue
                if row["Type"] == "POSITION_CLOSE":
                    e_stats[w]["vol"] += sf(row["Size"]) * sf(row["Price"])
                e_stats[w]["pnl"] += sf(row["Realized PnL"])

    print("GRVT Performance (Wed-Tue):")
    for w in g_weeks:
        s = g_stats[w]
        pnl = s["pnl"] - s["fund"] - s["fees"]
        print(f"{w} | Vol: ${s['vol']:,.2f} | PnL: ${pnl:+.2f}")

    print("\nEXT Performance (Tue-Mon):")
    for w in e_weeks:
        s = e_stats[w]
        print(f"{w} | Vol: ${s['vol']:,.2f} | PnL: ${s['pnl']:+.2f}")

if __name__ == "__main__":
    reaggregate()
