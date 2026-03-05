import asyncio
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.extended import ExtendedAuth
from decimal import Decimal

async def test_ondo_hedge():
    auth = ExtendedAuth()
    client = ExtendedClient(auth)
    # The client automatically logs in during _ensure_markets or similar, 
    # but let's ensure it has what it needs.
    
    print("🧪 Testing ONDO Hedge Placement on Extended...")
    try:
        # Try to place a tiny order to see the error
        # ONDO-USD on Extended
        # Let's try to fetch market info first to be sure
        await client._ensure_markets()
        market = client.markets_dict.get("ONDO-USD")
        if not market:
            print("❌ Market ONDO-USD not found on Extended!")
            return
            
        print(f"   Market Found. Mark Price: {market.market_stats.mark_price}")
        print(f"   Min Size: {market.trading_config.min_order_size}")
        
        res = await client.place_market_order(
            market_name="ONDO-USD",
            side="SELL",
            size="250.0" # Match the user's size in screenshot
        )
        print(f"✅ Success: {res}")
    except Exception as e:
        print(f"❌ FAILED: {type(e).__name__}: {e}")

    await client.sdk_client.close()

if __name__ == "__main__":
    asyncio.run(test_ondo_hedge())
