"""
Quick script to verify /pnl funding calculation is correct after the sign fix.
"""
import asyncio
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from datetime import datetime

async def verify_pnl_funding():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    print(f"🔍 --- VERIFYING /PNL FUNDING CALCULATION ---")
    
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
        
        # Calculate both ways
        old_way = 0.0  # Add amounts (incorrect)
        new_way = 0.0  # Subtract amounts (correct)
        
        for item in resp["result"]:
            amt = float(item.get("amount", 0) or 0)
            old_way += amt
            new_way -= amt
        
        print(f"\n📊 GRVT Funding Calculation:")
        print(f"  Old Method (+=):  ${old_way:+.2f}")
        print(f"  New Method (-=):  ${new_way:+.2f}")
        print(f"  Difference:       ${(new_way - old_way):+.2f}")
        
        print(f"\n✅ The /pnl report should now show:")
        print(f"   'Net Funding: ${new_way:+.2f}'")
        print(f"   (Previously showed: ${old_way:+.2f})")
        
    except Exception as e:
        print(f"❌ Error: {e}")
    
    await g_client.close()

if __name__ == "__main__":
    asyncio.run(verify_pnl_funding())
