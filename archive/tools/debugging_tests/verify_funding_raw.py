import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from pysdk import grvt_raw_types as types
from datetime import datetime

async def verify_funding():
    load_dotenv()
    
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    # Absolute Baseline
    baseline_date = "2026-01-14"
    baseline_ts = int(datetime.strptime(baseline_date, "%Y-%m-%d").timestamp() * 1000)
    baseline_ns = str(baseline_ts * 1000000)
    
    print(f"🔍 Fetching GRVT Funding payments since {baseline_date}...")
    
    req = types.ApiFundingPaymentHistoryRequest(
        sub_account_id=auth.account_id,
        start_time=baseline_ns,
        limit=1000
    )
    
    resp = await client.raw_client.funding_payment_history_v1(req)
    
    total = 0.0
    count = 0
    
    print("\nRecent Payments:")
    print("-" * 60)
    print(f"{'Time':<20} | {'Asset':<10} | {'Amount ($)':>10}")
    print("-" * 60)
    
    if hasattr(resp, "result") and resp.result:
        # Sort by time ascending to see timeline
        sorted_results = sorted(resp.result, key=lambda x: int(x.event_time))
        
        for item in sorted_results:
            amount = float(item.amount or 0)
            total += amount
            count += 1
            
            ts_ms = int(item.event_time) // 1000000
            dt = datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d %H:%M')
            
            # Only print first/last few if many
            if count <= 5 or count > len(resp.result) - 5:
                print(f"{dt:<20} | {item.instrument.split('_')[0]:<10} | {amount:>10.4f}")
            elif count == 6:
                print("...")
                
    print("-" * 60)
    print(f"✅ Total Funding Payments: {count}")
    print(f"💰 Summed Net Funding:    ${total:+,.4f}")
    
    await client.close()

if __name__ == "__main__":
    asyncio.run(verify_funding())
