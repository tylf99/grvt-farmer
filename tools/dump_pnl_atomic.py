import asyncio
import json
import os
from datetime import datetime
from dnaf.reports.pnl_report import PnLReportGenerator
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dotenv import load_dotenv

async def dump_data():
    load_dotenv()
    g = GRVTClient(GRVTAuth())
    e = ExtendedClient(ExtendedAuth())
    db = TradeLogger()
    r_gen = PnLReportGenerator(g, e, db)
    
    # Generate the official report
    report = await r_gen.generate_report()
    
    # Also fetch raw individual items to ensure we have platform breakdown
    since_ts = int(datetime(2026, 1, 14).timestamp() * 1000)
    ext_raw = await r_gen._fetch_ext_positions_history(since_ts)
    grvt_raw = await r_gen._fetch_grvt_fill_history(since_ts)
    
    # Calculate funding per date for GRVT
    # (Since calculate_funding isn't a simple method, we'll just use the total)
    # Actually let's just get the raw funding items too
    since_ns = str(since_ts * 1000000)
    g_path = g.raw_client.td_rpc + "/full/v1/funding_payment_history"
    g_body = {"sub_account_id": g.auth.account_id, "limit": 1000, "start_time": since_ns}
    g_resp = await g.raw_client._post(True, g_path, g_body)
    funding_raw = g_resp.get("result", [])

    data = {
        "summary": {
            "grand_total": report.get("grand_total"),
            "price_pnl": report.get("price_pnl"),
            "grvt_funding": report.get("grvt_funding"),
            "grand_total_vol": report.get("grand_total_vol")
        },
        "ext_items": ext_raw,
        "grvt_items": grvt_raw,
        "funding_items": funding_raw
    }
    
    with open("pnl_data_atomic.json", "w") as f:
        json.dump(data, f, indent=2)
    print("✅ PnL Data Atomic Dumped.")

    await g.close(); await e.close()

if __name__ == "__main__":
    asyncio.run(dump_data())
