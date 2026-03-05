import json
from datetime import datetime

with open("golden_master_trades.json", "r") as f:
    data = json.load(f)

print(f"Export Time: {data['timestamp']}")
print(f"GRVT Fills: {len(data['grvt_fills'])}")
print(f"EXT Positions: {len(data['ext_positions'])}")
print(f"GRVT Funding: {len(data['grvt_funding'])}")

print("\n--- GRVT RECONCILIATION ---")
g_total_rpnl = 0.0
g_total_fee = 0.0
for f in data["grvt_fills"]:
    rpnl = float(f.get("realized_pnl", 0) or 0)
    fee = float(f.get("fee", 0) or 0)
    g_total_rpnl += rpnl
    g_total_fee += fee
print(f"GRVT Realized PnL (Raw): {g_total_rpnl:+.4f}")
print(f"GRVT Total Fees: {g_total_fee:.4f}")
print(f"GRVT Net PnL (RPnL - Fee): {g_total_rpnl - g_total_fee:+.4f}")

print("\n--- EXT RECONCILIATION ---")
e_total_rpnl = 0.0
for p in data["ext_positions"]:
    if p.get("closed_time"):
        rpnl = float(p.get("realised_pnl", 0) or 0)
        e_total_rpnl += rpnl
print(f"EXT Total Realized PnL: {e_total_rpnl:+.4f}")

print("\n--- FUNDING RECONCILIATION ---")
gf_total = 0.0
for f in data["grvt_funding"]:
    amnt = float(f.get("amount", 0) or 0)
    gf_total += amnt
print(f"GRVT Total Funding: {gf_total:+.4f}")

grand_total = (g_total_rpnl - g_total_fee) + e_total_rpnl + gf_total
print(f"\nGRAND TOTAL (Trades + Fees + Funding): {grand_total:+.4f}")

print("\n--- SEARCHING FOR DISCREPANCIES ---")
target_vals = [1.03, 1.04, 53.0, 52.5, 42.24]
for fill in data["grvt_fills"]:
    ts = datetime.fromtimestamp(int(fill["event_time"])//1000000000).strftime("%Y-%m-%d")
    for v in target_vals:
        if abs(float(fill["realized_pnl"] or 0) - v) < 0.1:
            print(f"Match GRVT Fill: {ts} | {fill['instrument']} | PnL={fill['realized_pnl']}")

for pos in data["ext_positions"]:
    if pos.get("closed_time"):
        ts = datetime.fromtimestamp(pos["closed_time"]//1000).strftime("%Y-%m-%d")
        for v in target_vals:
            if abs(float(pos["realised_pnl"] or 0) - v) < 0.1:
                print(f"Match EXT Pos: {ts} | {pos['market']} | PnL={pos['realised_pnl']}")

# Search grvt_funding for f6 entries
for item in data["grvt_funding"]:
    dt = datetime.fromtimestamp(int(item["event_time"])//1000000000).strftime("%Y-%m-%d")
    if "2026-02-06" in dt:
        print(f"Feb 6 GRVT Funding: {item}")
    if abs(float(item["amount"]) - 1.03) < 0.05:
         print(f"Match GRVT Funding ({dt}): {item}")
