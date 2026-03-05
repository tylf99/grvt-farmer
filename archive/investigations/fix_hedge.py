import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def fix_hedge():
    load_dotenv()
    
    # Correct Auth params from dnaf/auth/extended.py
    auth = ExtendedAuth(
        api_key=os.getenv("EXT_API_KEY"),
        stark_key=os.getenv("EXT_STARK_KEY"),
        vault_id=os.getenv("EXT_VAULT_ID"),
        env=os.getenv("ENV") or "mainnet"
    )
    client = ExtendedClient(auth)
    
    asset = "WLFI"
    # The naked leg on GRVT is SHORT 1200.
    # We need to open LONG 1200 on Extended.
    size = 1200.0
    side = "BUY"
    
    print(f"🚨 EMERGENCY HEDGE: Opening {side} {size} {asset} on Extended...")
    
    # Verify Market Name
    try:
        markets = await client.sdk_client.markets_info.get_markets()
        market_list = [m.name for m in markets.data]
        print(f"Available Markets: {market_list}")
        
        target_mkt = None
        for m in market_list:
            if m.startswith(asset):
                target_mkt = m
                break
        
        if not target_mkt:
            print(f"❌ Could not find market for {asset}")
            return

        print(f"Found Market: {target_mkt}. Placing order...")
        res = await client.place_market_order(market_name=target_mkt, side=side, size=str(size))
        print(f"✅ SUCCESS: Order ID {res.get('order_id') or res.get('id')}")
        print(f"Raw Response: {res}")
        
    except Exception as e:
        print(f"❌ FAILED to hedge: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(fix_hedge())
