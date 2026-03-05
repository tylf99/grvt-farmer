import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from datetime import datetime

async def grvt_funding_audit():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    print(f"📊 --- GRVT FUNDING RAW AUDIT (SINCE JAN 14) ---")
    
    try:
        # Fetch all funding since Jan 14 baseline
        baseline_ts = int(datetime.strptime("2026-01-14", "%Y-%m-%d").timestamp() * 1000)
        baseline_ns = str(baseline_ts * 1000000)
        
        path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        body = {
            "sub_account_id": g_auth.account_id,
            "start_time": baseline_ns,
            "limit": 1000
        }
        resp = await g_client.raw_client._post(True, path, body)
        
        if "result" not in resp:
            print("❌ No funding history found.")
            return

        items = resp["result"]
        print(f"\nFound {len(items)} funding events.")
        print(f"{'Timestamp':<20} | {'Instrument':<15} | {'Raw Amount':<15} | {'PnL Impact'}")
        print("-" * 70)
        
        total_raw = 0.0
        total_pnl = 0.0
        
        # Sort by time
        sorted_items = sorted(items, key=lambda x: int(x.get("event_time", 0)))
        
        for item in sorted_items:
            ts_ns = int(item.get("event_time", 0))
            dt = datetime.fromtimestamp(ts_ns // 1000000000).strftime('%Y-%m-%d %H:%M')
            inst = item.get("instrument", "").split("_")[0]
            raw_amt = float(item.get("amount", 0) or 0)
            pnl_impact = -raw_amt
            
            total_raw += raw_amt
            total_pnl += pnl_impact
            
            # Print only unique per hour/asset if too many, or just first/last few
            # For 6.32, it's likely a manageable amount
            print(f"{dt:<20} | {inst:<15} | {raw_amt:>15.6f} | {pnl_impact:>10.6f}")

        print("-" * 70)
        print(f"{'TOTALS':<20} | {'':<15} | {total_raw:>15.6f} | {total_pnl:>10.6f}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
    
    await g_client.close()

if __name__ == "__main__":
    asyncio.run(grvt_funding_audit())
