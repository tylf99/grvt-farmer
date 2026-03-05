import asyncio
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def fetch_stats(client, start_date, end_date, platform):
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
    start_ts = int(start_dt.timestamp() * 1000)
    end_ts = int(end_dt.timestamp() * 1000)
    start_ns = str(start_ts * 1000000)
    
    total_vol = 0.0
    total_fees = 0.0
    total_funding = 0.0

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
                    bd = getattr(p, 'realised_pnl_breakdown', None)
                    if bd:
                        total_fees += abs(float(bd.open_fees or 0)) + abs(float(bd.close_fees or 0))
                        total_funding += float(bd.funding_fees or 0)
            
            if len(resp.data) < 100:
                break
            cursor = getattr(resp, 'cursor', None) or getattr(resp, 'next_cursor', None)
            if not cursor:
                break

    else: # GRVT
        # Fills (Historical Buffer)
        cursor = None
        while True:
            path = client.raw_client.td_rpc + "/full/v1/fill_history"
            body = {
                "sub_account_id": client.auth.account_id, 
                "limit": 1000,
                "start_time": start_ns,
                "cursor": cursor
            }
            resp = await client.raw_client._post(True, path, body)
            fills = resp.get("result", [])
            if not fills:
                break
            
            for f in fills:
                ts = int(f.get("event_time", 0)) // 1000000
                if start_ts <= ts <= end_ts:
                    total_vol += float(f.get("size", 0)) * float(f.get("price", 0))
                    total_fees += abs(float(f.get("fee", 0)))
            
            if len(fills) < 1000:
                break
            cursor = resp.get("cursor")
            if not cursor:
                break
        
        # Funding (Historical Buffer)
        cursor = None
        while True:
            f_path = client.raw_client.td_rpc + "/full/v1/funding_payment_history"
            f_body = {
                "sub_account_id": client.auth.account_id, 
                "limit": 1000,
                "start_time": start_ns,
                "cursor": cursor
            }
            f_resp = await client.raw_client._post(True, f_path, f_body)
            items = f_resp.get("result", [])
            if not items:
                break
            for item in items:
                ts = int(item.get("event_time", 0)) // 1000000
                if start_ts <= ts <= end_ts:
                    total_funding += float(item.get("amount", 0))
            if len(items) < 1000:
                break
            cursor = f_resp.get("cursor")
            if not cursor:
                break

    return {
        "vol": total_vol,
        "fees": total_fees,
        "funding": total_funding,
        "total_cost": total_fees + total_funding
    }

async def main():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)

    # Note: User provided 1.14 total points for GRVT. 
    # Current Feb 11-17 points = 0.52.
    # Residual = 1.14 - 0.52 = 0.62.
    # I will fetch vol/funding for all weeks and then calculate the report.

    grvt_weeks = [
        ("Jan 28 - Feb 03", "2026-01-28", "2026-02-03"),
        ("Feb 04 - Feb 10", "2026-02-04", "2026-02-10"),
        ("Feb 11 - Feb 17", "2026-02-11", "2026-02-17"),
    ]

    ext_weeks = [
        ("Jan 27 - Feb 02", "2026-01-27", "2026-02-02", 0.2),
        ("Feb 03 - Feb 09", "2026-02-03", "2026-02-09", 2.2),
        ("Feb 10 - Feb 16", "2026-02-10", "2026-02-16", 4.4),
    ]

    print("📊 WEEKLY DATA RE-AUDIT (EXHAUSTIVE)")
    
    print("\n[GRVT]")
    for label, start, end in grvt_weeks:
        stats = await fetch_stats(g_client, start, end, "GRVT")
        print(f"{label}: Vol=${stats['vol']:,.2f}, Fees=${stats['fees']:.2f}, Funding=${stats['funding']:+.2f}, NetCost=${stats['total_cost']:+.2f}")

    print("\n[EXT]")
    for label, start, end, pts in ext_weeks:
        stats = await fetch_stats(e_client, start, end, "EXT")
        cpp = stats['total_cost'] / pts if pts > 0 else 0
        print(f"{label}: Vol=${stats['vol']:,.2f}, Fees=${stats['fees']:.2f}, Funding=${stats['funding']:+.2f}, NetCost=${stats['total_cost']:+.2f}, Pts={pts}, Cost/Pt=${cpp:.4f}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(main())
