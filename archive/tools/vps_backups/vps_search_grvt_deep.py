import asyncio
import os
import sys
from decimal import Decimal

# Setup paths
sys.path.append("/root/grvt-farmer")
os.environ["DNAF_ENV"] = "mainnet"

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from pysdk import grvt_raw_types as types

async def search_grvt_deep():
    grvt_auth = GRVTAuth()
    grvt = GRVTClient(grvt_auth)
    
    # 1. Verify account info
    print("--- GRVT Account Audit ---")
    try:
        summary = await grvt.get_account_summary()
        print(f"Auth Account ID: {grvt_auth.account_id}")
        if summary:
            # Depending on SDK, it might be result.sub_account_id
            print(f"Reality Account ID: {summary.get('sub_account_id')}")
    except Exception as e:
        print(f"Summary Error: {e}")

    # 2. Deep Instrument Search
    instruments = ["LIT_USDT_Perp", "ZEC_USDT_Perp"]
    for inst in instruments:
        print(f"\n🔍 Deep Search for {inst} on GRVT...")
        try:
            # Using trade_history_v1 with instrument filter
            req = types.ApiTradeHistoryRequest(
                instrument=inst,
                limit=100
            )
            # We need to use the raw client directly
            resp = await grvt.raw_client.trade_history_v1(req)
            if resp.result:
                print(f"  Found {len(resp.result)} trades for {inst}:")
                for f in resp.result[:10]:
                    print(f"    - TradeID={f.trade_id}, Side={'BUY' if f.is_buyer else 'SELL'}, Size={f.size}, Price={f.price}, TS={f.event_time}")
            else:
                print(f"  ❌ No trades found via trade_history_v1 for {inst}.")
        except Exception as e:
            print(f"  Error: {e}")

if __name__ == "__main__":
    asyncio.run(search_grvt_deep())
