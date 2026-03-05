import asyncio
import os
from datetime import datetime, timezone
from dotenv import load_dotenv

import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

def get_grvt_week_label(dt):
    windows = [
        ("Jan 14 - Jan 20", datetime(2026, 1, 14, tzinfo=timezone.utc), datetime(2026, 1, 20, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 21 - Jan 27", datetime(2026, 1, 21, tzinfo=timezone.utc), datetime(2026, 1, 27, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 28 - Feb 03", datetime(2026, 1, 28, tzinfo=timezone.utc), datetime(2026, 2, 3, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 04 - Feb 10", datetime(2026, 2, 4, tzinfo=timezone.utc), datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 11 - Feb 17", datetime(2026, 2, 11, tzinfo=timezone.utc), datetime(2026, 2, 17, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 18 - Feb 24", datetime(2026, 2, 18, tzinfo=timezone.utc), datetime(2026, 2, 24, 23, 59, 59, tzinfo=timezone.utc)),
    ]
    for label, start, end in windows:
        if start <= dt <= end: return label
    return "Other"

async def fetch_grvt(env, g_stats, since_ns):
    print(f"Fetching GRVT {env}...")
    auth = GRVTAuth(env=env)
    g_client = GRVTClient(auth)
    
    seen_ids = set()
    fills = []
    cursor = None
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": since_ns, "cursor": cursor}
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        if not res: break
        for f in res:
            if f["trade_id"] not in seen_ids:
                seen_ids.add(f["trade_id"])
                fills.append(f)
        if len(res) < 1000: break
        cursor = resp.get("cursor")
        if not cursor: break

    for f in fills:
        ts_ns = int(f["event_time"])
        dt = datetime.fromtimestamp(ts_ns // 1000000000, tz=timezone.utc)
        w = get_grvt_week_label(dt)
        if w in g_stats:
            g_stats[w]["vol"] += float(f["size"]) * float(f["price"])
            g_stats[w]["pnl"] += float(f.get("realized_pnl", 0) or 0)
            g_stats[w]["fees"] += abs(float(f.get("fee", 0) or 0))

    cursor = None
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": since_ns, "cursor": cursor}
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        if not res: break
        for item in res:
            ts_ns = int(item["event_time"])
            dt = datetime.fromtimestamp(ts_ns // 1000000000, tz=timezone.utc)
            w = get_grvt_week_label(dt)
            if w in g_stats:
                g_stats[w]["fund"] -= float(item.get("amount", 0) or 0)
        if len(res) < 1000: break
        cursor = resp.get("cursor")
        if not cursor: break

    await g_client.close()

async def debug_audit():
    load_dotenv()
    
    since_dt = datetime(2026, 1, 13, tzinfo=timezone.utc)
    since_ts = int(since_dt.timestamp() * 1000)
    since_ns = str(since_ts * 1000000)
    
    g_weeks = ["Jan 14 - Jan 20", "Jan 21 - Jan 27", "Jan 28 - Feb 03", "Feb 04 - Feb 10", "Feb 11 - Feb 17", "Feb 18 - Feb 24"]
    g_stats = {w: {"vol": 0.0, "pnl": 0.0, "fund": 0.0, "fees": 0.0} for w in g_weeks}

    await fetch_grvt("testnet", g_stats, since_ns)
    await fetch_grvt("mainnet", g_stats, since_ns)

    print("\nGRVT STATS (Combined Mainnet + Testnet):")
    for w in g_weeks:
        s = g_stats[w]
        pnl = s["pnl"] + s["fund"] - s["fees"]
        cost = -pnl
        print(f"| {w} | ${s['vol']:,.2f} | ${s['pnl']:+.2f} | ${s['fund']:+.2f} | -${s['fees']:.2f} | **${pnl:+.2f}** | **${cost:+.2f}** |")

if __name__ == "__main__":
    asyncio.run(debug_audit())
