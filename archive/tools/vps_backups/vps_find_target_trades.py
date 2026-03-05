import asyncio
import os
import sys
from decimal import Decimal

# Setup paths
sys.path.append("/root/grvt-farmer")
os.environ["DNAF_ENV"] = "mainnet"

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types

async def find_trades():
    grvt_auth = GRVTAuth()
    ext_auth = ExtendedAuth()
    
    grvt = GRVTClient(grvt_auth)
    ext = ExtendedClient(ext_auth)
    
    instruments = ["LIT_USDT_Perp", "ZEC_USDT_Perp"]
    
    print("--- Target Trade Search (Mainnet) ---")
    
    for inst in instruments:
        print(f"\n🔍 Searching for {inst} fills on GRVT...")
        try:
            # Using fill_history instead of trade_history to see if it makes a difference
            req = types.ApiFillHistoryRequest(
                sub_account_id=grvt_auth.account_id,
                # Filter by instrument if possible? 
                # ApiFillHistoryRequest doesn't have instrument filter, but we filter in code
                limit=100
            )
            resp = await grvt.raw_client.fill_history_v1(req)
            found = False
            if resp.result:
                for f in resp.result:
                    if f.instrument == inst:
                        print(f"  ✅ Found: TradeID={f.trade_id}, Side={'BUY' if f.is_buyer else 'SELL'}, Size={f.size}, Price={f.price}, TS={f.event_time}")
                        found = True
            if not found:
                print(f"  ❌ No fills found for {inst} in last 100 fills.")
        except Exception as e:
            print(f"  Error on GRVT {inst}: {e}")

    markets = ["LIT-USD", "ZEC-USD"]
    for m in markets:
        print(f"\n🔍 Searching for {m} trades on Extended...")
        try:
            trades = await ext.get_trades(market_name=m, limit=20)
            if trades:
                for t in trades:
                    # 'id', 'market', 'side', 'size', 'price', 'created_time'
                    print(f"  ✅ Found: ID={t.get('id')}, Side={t.get('side')}, Size={t.get('size')}, Price={t.get('price')}, TS={t.get('created_time')}")
            else:
                 print(f"  ❌ No trades found for {m}.")
        except Exception as e:
            print(f"  Error on Extended {m}: {e}")

if __name__ == "__main__":
    asyncio.run(find_trades())
