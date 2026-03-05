import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types

async def fetch_stats(client, start_date, end_date, platform):
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    start_ts = int(start_dt.timestamp() * 1000)
    end_ts = int(end_dt.timestamp() * 1000)
    start_ns = str(start_ts * 1000000)
    
    total_vol = 0.0
    total_pnl = 0.0

    if platform == "EXT":
        cursor = None
        while True:
            resp = await client.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
            if not resp or not resp.data:
                break
            for p in resp.data:
                closed_time = int(getattr(p, 'closed_time', 0) or 0)
                if start_ts <= closed_time <= end_ts:
                    vol = float(p.size) * (float(p.open_price) + float(p.exit_price))
                    total_vol += vol
                    # Realized PnL on EXT includes everything (price, fees, funding)
                    total_pnl += float(getattr(p, 'realised_pnl', 0) or 0)
            if len(resp.data) < 100: break
            cursor = getattr(resp, 'cursor', None) or getattr(resp, 'next_cursor', None)
            if not cursor: break
        
        # Invert to get "Cost": Profit of $100 = Cost of -$100
        net_cost = -total_pnl

    else: # GRVT
        # Fills (Price PnL + Fees)
        cursor = None
        while True:
            path = client.raw_client.td_rpc + "/full/v1/fill_history"
            body = {"sub_account_id": client.auth.account_id, "limit": 1000, "start_time": start_ns, "cursor": cursor}
            resp = await client.raw_client._post(True, path, body)
            fills = resp.get("result", [])
            if not fills: break
            for f in fills:
                ts = int(f.get("event_time", 0)) // 1000000
                if start_ts <= ts <= end_ts:
                    total_vol += float(f.get("size", 0)) * float(f.get("price", 0))
                    # GRVT realized_pnl is price impact. We subtract fee.
                    total_pnl += float(f.get("realized_pnl", 0) or 0) - float(f.get("fee", 0) or 0)
            if len(fills) < 1000: break
            cursor = resp.get("cursor")
            if not cursor: break
        
        # Funding
        cursor = None
        while True:
            f_path = client.raw_client.td_rpc + "/full/v1/funding_payment_history"
            f_body = {"sub_account_id": client.auth.account_id, "limit": 1000, "start_time": start_ns, "cursor": cursor}
            f_resp = await client.raw_client._post(True, f_path, f_body)
            items = f_resp.get("result", [])
            if not items: break
            for item in items:
                ts = int(item.get("event_time", 0)) // 1000000
                if start_ts <= ts <= end_ts:
                    # amount negative = profit (receipt). Subtracting it adds to PnL.
                    total_pnl -= float(item.get("amount", 0) or 0)
            if len(items) < 1000: break
            cursor = f_resp.get("cursor")
            if not cursor: break
        
        net_cost = -total_pnl

    return {"vol": total_vol, "net_cost": net_cost}

async def main():
    load_dotenv()
    g_client = GRVTClient(GRVTAuth())
    e_client = ExtendedClient(ExtendedAuth())

    grvt_weeks = [
        ("Jan 14 - Jan 20", "2026-01-14", "2026-01-20"),
        ("Jan 21 - Jan 27", "2026-01-21", "2026-01-27"),
        ("Jan 28 - Feb 03", "2026-01-28", "2026-02-03"),
        ("Feb 04 - Feb 10", "2026-02-04", "2026-02-10"),
        ("Feb 11 - Feb 17", "2026-02-11", "2026-02-17"),
    ]

    ext_weeks = [
        ("Jan 27 - Feb 02", "2026-01-27", "2026-02-02"),
        ("Feb 03 - Feb 09", "2026-02-03", "2026-02-09"),
        ("Feb 10 - Feb 16", "2026-02-10", "2026-02-16"),
    ]

    print("📊 PNL-BASED COST CALCULATION")
    print("\n[GRVT]")
    for label, start, end in grvt_weeks:
        stats = await fetch_stats(g_client, start, end, "GRVT")
        print(f"{label}: Vol=${stats['vol']:,.2f}, NetCost=${stats['net_cost']:+.2f}")

    print("\n[EXT]")
    for label, start, end in ext_weeks:
        stats = await fetch_stats(e_client, start, end, "EXT")
        print(f"{label}: Vol=${stats['vol']:,.2f}, NetCost=${stats['net_cost']:+.2f}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(main())
