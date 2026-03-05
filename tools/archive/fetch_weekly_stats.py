import asyncio
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from decimal import Decimal

async def fetch_stats(client, start_date, end_date, platform):
    start_ts = int(datetime.strptime(start_date, "%Y-%m-%d").replace(hour=0, minute=0, second=0).timestamp() * 1000)
    end_ts = int(datetime.strptime(end_date, "%Y-%m-%d").replace(hour=23, minute=59, second=59).timestamp() * 1000)
    
    total_vol = 0.0
    total_fees = 0.0
    total_funding = 0.0

    if platform == "EXT":
        # Positions history for EXT
        resp = await client.sdk_client.account.get_positions_history(limit=500)
        if resp.data:
            for p in resp.data:
                # Use closed_time for realization window
                closed_time = int(getattr(p, 'closed_time', 0) or 0)
                if start_ts <= closed_time <= end_ts:
                    total_vol += float(p.size) * float(p.exit_price or p.open_price) * 2 # In/Out
                    bd = getattr(p, 'realised_pnl_breakdown', None)
                    if bd:
                        total_fees += abs(float(bd.open_fees or 0)) + abs(float(bd.close_fees or 0))
                        # Funding is a cost if negative in realized_pnl but here we want "costs" as positive numbers for the table
                        # Actually let's just use net funding pnl impact.
                        # For EXT, funding is already in realised_pnl. 
                        # But user wants "costs". Usually fees + funding.
                        total_funding += abs(float(bd.funding_fees or 0)) if float(bd.funding_fees or 0) < 0 else -abs(float(bd.funding_fees or 0))

    else: # GRVT
        # Fills for volume/fees
        path = client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": client.auth.account_id, "limit": 1000}
        resp = await client.raw_client._post(True, path, body)
        if "result" in resp:
            for f in resp["result"]:
                ts = int(f.get("event_time", 0)) // 1000000
                if start_ts <= ts <= end_ts:
                    total_vol += float(f.get("size", 0)) * float(f.get("price", 0))
                    total_fees += abs(float(f.get("fee", 0)))
        
        # Funding for GRVT
        f_path = client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        f_body = {"sub_account_id": client.auth.account_id, "limit": 1000}
        f_resp = await client.raw_client._post(True, f_path, f_body)
        if "result" in f_resp:
            for item in f_resp["result"]:
                ts = int(item.get("event_time", 0)) // 1000000
                if start_ts <= ts <= end_ts:
                    amt = float(item.get("amount", 0))
                    # amount positive = paid (cost), amount negative = received (rebate)
                    total_funding += amt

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

    # GRVT Weeks
    grvt_weeks = [
        ("2026-01-28", "2026-02-03"),
        ("2026-02-04", "2026-02-10"),
        ("2026-02-11", "2026-02-17"),
    ]

    # EXT Weeks
    ext_weeks = [
        ("2026-01-27", "2026-02-02"),
        ("2026-02-03", "2026-02-09"),
        ("2026-02-10", "2026-02-16"),
    ]

    print("📊 WEEKLY DATA FETCH")
    
    print("\n--- GRVT ---")
    for start, end in grvt_weeks:
        stats = await fetch_stats(g_client, start, end, "GRVT")
        print(f"{start} to {end}: Vol=${stats['vol']:,.2f}, Fees=${stats['fees']:.2f}, Funding=${stats['funding']:+.2f}, Cost=${stats['total_cost']:.2f}")

    print("\n--- EXT ---")
    for start, end in ext_weeks:
        stats = await fetch_stats(e_client, start, end, "EXT")
        print(f"{start} to {end}: Vol=${stats['vol']:,.2f}, Fees=${stats['fees']:.2f}, Funding=${stats['funding']:+.2f}, Cost=${stats['total_cost']:.2f}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(main())
