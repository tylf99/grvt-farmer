#!/usr/bin/env python3
"""
Definitive Audit Script - Uses v3 CSV with correct sign conventions.

GRVT Sign Conventions (per SESSION_SUMMARY.md):
- Funding: Negative = Profit (being paid), Positive = Cost (paying)
- Fees: Negative = Profit (maker rebate), Positive = Cost (taker fee)
- Realized PnL: Standard (positive = profit, negative = loss)

Extended (X10) Sign Conventions:
- realised_pnl: Already includes fees and funding, use directly
"""
import csv
from datetime import datetime, timezone

def get_week_label(dt):
    """Get the week label for a given datetime."""
    windows = [
        ("Jan 14 - Jan 20", datetime(2026, 1, 14, tzinfo=timezone.utc), datetime(2026, 1, 20, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 21 - Jan 27", datetime(2026, 1, 21, tzinfo=timezone.utc), datetime(2026, 1, 27, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 28 - Feb 03", datetime(2026, 1, 28, tzinfo=timezone.utc), datetime(2026, 2, 3, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 04 - Feb 10", datetime(2026, 2, 4, tzinfo=timezone.utc), datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 11 - Feb 17", datetime(2026, 2, 11, tzinfo=timezone.utc), datetime(2026, 2, 17, 23, 59, 59, tzinfo=timezone.utc)),
    ]
    for label, start, end in windows:
        if start <= dt <= end:
            return label
    return "Other"


def safe_float(val):
    """Safely convert a value to float."""
    if not val or val == "N/A" or val == "INC":
        return 0.0
    try:
        return float(val)
    except:
        return 0.0


def main():
    weeks = ["Jan 14 - Jan 20", "Jan 21 - Jan 27", "Jan 28 - Feb 03", "Feb 04 - Feb 10", "Feb 11 - Feb 17"]
    g_stats = {w: {"vol": 0.0, "rpnl": 0.0, "fund": 0.0, "fees": 0.0} for w in weeks}
    e_stats = {w: {"vol": 0.0, "rpnl": 0.0} for w in weeks}
    
    print("=== DEFINITIVE AUDIT FROM v3 CSV ===")
    
    with open("forensic_audit_master_v3.csv", "r") as f:
        reader = csv.DictReader(f)
        row_count = 0
        for row in reader:
            row_count += 1
            try:
                dt = datetime.strptime(row["Timestamp"], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            
            w = get_week_label(dt)
            if w == "Other":
                continue
            
            rpnl = safe_float(row["Realized PnL"])
            fund = safe_float(row["Funding PnL"])
            fees = safe_float(row["Fees"])
            
            if row["Platform"] == "GRVT":
                # Volume from fills only
                if row["Type"] == "FILL":
                    size = safe_float(row["Size"])
                    price = safe_float(row["Price"])
                    g_stats[w]["vol"] += size * price
                
                # Realized PnL (standard convention)
                g_stats[w]["rpnl"] += rpnl
                
                # Funding (raw value - will negate in calculation)
                g_stats[w]["fund"] += fund
                
                # Fees (raw value - will negate in calculation)
                g_stats[w]["fees"] += fees
            else:
                # EXT
                if row["Type"] == "POSITION_CLOSE":
                    size = safe_float(row["Size"])
                    price = safe_float(row["Price"])
                    e_stats[w]["vol"] += size * price
                e_stats[w]["rpnl"] += rpnl
    
    print(f"Processed {row_count} rows from CSV")
    
    # Generate PERFORMANCE.md
    pts_labels = [0.10, 0.04, 0.30, 0.18, 0.52]
    e_pts_labels = [0.0, 0.0, 0.2, 2.2, 4.4]
    
    md = "# Weekly DEX Performance & Points Tracking (DEFINITIVE AUDIT)\n\n"
    md += "> [!IMPORTANT]\n"
    md += "> **Source of Truth**: This report is generated from forensic_audit_master_v3.csv with correct sign conventions.\n"
    md += "> **Sign Conventions Applied**:\n"
    md += "> - GRVT Funding: Negative = Profit (being paid), Positive = Cost (paying)\n"
    md += "> - GRVT Fees: Negative = Profit (maker rebate), Positive = Cost (taker fee)\n"
    md += "> - Extended PnL: Already includes fees and funding (use directly)\n\n"
    
    # GRVT Table
    md += "## GRVT Weekly Performance\n\n"
    md += "| Week (UTC) | Volume | Realized PnL | Net Funding | Net Fees | Total PnL | Net Cost | Points | Cost / Pt |\n"
    md += "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
    
    tg_vol = tg_pnl = tg_cost = 0.0
    for i, w in enumerate(weeks):
        s = g_stats[w]
        # CORRECT FORMULA: PnL = Realized - Funding - Fees
        # (because negative funding = profit, negative fees = rebate)
        total_pnl = s["rpnl"] - s["fund"] - s["fees"]
        cost = -total_pnl
        pts = pts_labels[i]
        cpp = abs(cost / pts) if pts > 0 else 0
        
        md += f"| {w} | ${s['vol']:,.2f} | ${s['rpnl']:+.2f} | ${s['fund']:+.2f} | ${s['fees']:+.2f} | **${total_pnl:+.2f}** | **${cost:+.2f}** | {pts} | **${cpp:,.2f}** |\n"
        tg_vol += s["vol"]
        tg_pnl += total_pnl
        tg_cost += cost
    
    md += f"| **TOTAL** | **${tg_vol:,.2f}** | | | | **${tg_pnl:+.2f}** | **${tg_cost:+.2f}** | **1.14** | **${abs(tg_cost/1.14):,.2f}** |\n\n"
    
    # EXT Table
    md += "## Extended Weekly Performance\n\n"
    md += "| Week (UTC) | Volume | Realized PnL | Net Cost | Points | Cost / Pt |\n"
    md += "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
    
    te_vol = te_pnl = te_cost = 0.0
    for i, w in enumerate(weeks):
        s = e_stats[w]
        cost = -s["rpnl"]
        pts = e_pts_labels[i]
        cpp = abs(cost / pts) if pts > 0 else 0
        
        md += f"| {w} | ${s['vol']:,.2f} | ${s['rpnl']:+.2f} | **${cost:+.2f}** | {pts} | **${cpp:,.2f}** |\n"
        te_vol += s["vol"]
        te_pnl += s["rpnl"]
        te_cost += cost
    
    md += f"| **TOTAL** | **${te_vol:,.2f}** | **${te_pnl:+.2f}** | **${te_cost:+.2f}** | **6.80** | **${abs(te_cost/6.80):,.2f}** |\n\n"
    
    # Summary
    combined_vol = tg_vol + te_vol
    combined_pnl = tg_pnl + te_pnl
    
    md += "## Summary Totals\n\n"
    md += "| Metric | Total Value (Audited) |\n"
    md += "| :--- | :--- |\n"
    md += f"| **Total Volume** | ${combined_vol:,.2f} |\n"
    md += f"| **GRAND TOTAL PNL** | **${combined_pnl:+.2f}** |\n"
    md += f"| **Total Points** | 7.94 |\n\n"
    
    md += "> [!IMPORTANT]\n"
    md += f"> **Absolute True All-Time PnL**: **${combined_pnl:+.2f}**\n"
    md += "> This report is generated from forensic_audit_master_v3.csv with correct sign conventions.\n"
    
    with open("PERFORMANCE.md", "w") as f:
        f.write(md)
    
    print(f"\n=== SUMMARY ===")
    print(f"GRVT Realized PnL: ${sum(s['rpnl'] for s in g_stats.values()):+.2f}")
    print(f"GRVT Funding (raw): ${sum(s['fund'] for s in g_stats.values()):+.2f}")
    print(f"GRVT Fees (raw): ${sum(s['fees'] for s in g_stats.values()):+.2f}")
    print(f"GRVT Total PnL: ${tg_pnl:+.2f}")
    print(f"EXT Total PnL: ${te_pnl:+.2f}")
    print(f"Combined PnL: ${combined_pnl:+.2f}")
    print(f"\n✅ PERFORMANCE.md generated")


if __name__ == "__main__":
    main()
