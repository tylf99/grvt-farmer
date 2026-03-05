import asyncio
import logging
import time
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.config import settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def run_test():
    print(f"🔥 STARTING ATOMIC MAINNET HEDGE TEST (Environment: {settings.ENV})")
    if settings.ENV != "mainnet":
        print("❌ ABORTING: ENV is not 'mainnet'.")
        return

    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    # Symbols
    g_sym = "BTC_USDT_Perp"
    e_sym = "BTC-USD"
    size = "0.002" # Minimal BTC size (0.002 * 96k = $192) to satisfy $100 notional and precision
    
    print(f"\n📊 Checking Tickers...")
    g_ticker = await grvt.get_ticker(g_sym)
    print(f"   GRVT BTC: Last={g_ticker['last_price']}, Bid={g_ticker['bid']}, Ask={g_ticker['ask']}")
    
    # Place it at a price that won't get filled instantly but is close
    # Let's place a BUY order at $10 below bid (Maker)
    maker_price = Decimal(str(g_ticker['bid'])) - Decimal("10")
    # GRVT precision
    g_tick = await grvt.get_instrument_tick_size(g_sym)
    g_tick = Decimal(str(g_tick))
    maker_price = (maker_price / g_tick).quantize(Decimal("1")) * g_tick
    
    print(f"\n🚀 Placing GRVT MAKER (BUY {size} @ {maker_price})...")
    res = await grvt.place_limit_order(g_sym, "BUY", size, f"{maker_price:.1f}", post_only=True)
    
    if "error" in res or "code" in res and res.get("status") != 200:
        print(f"❌ Limit Order Failed: {res}")
        await grvt.close()
        await ext.close()
        return

    order_id = res.get("order_id")
    client_order_id = res.get("client_order_id")
    print(f"✅ Order Result: {res}")
    print(f"✅ Tracking Order ID: {order_id} | Client ID: {client_order_id}")
    print(f"⏳ Waiting for fill...")
    
    start_time = time.time()
    filled = False
    
    try:
        while time.time() - start_time < 300: # 5 minute timeout
            # Try order_id first, then client_order_id
            status = await grvt.get_order(order_id=order_id, client_order_id=client_order_id)
            # Depending on SDK, status might be a string or field
            state = status.get("status")
            filled_size = float(status.get("filled_size", 0))
            
            if filled_size >= float(size):
                print(f"🎯 FILL DETECTED! (Filled: {filled_size})")
                filled = True
                break
            
            if state in ["FILLED", "PARTIALLY_FILLED"] and filled_size > 0:
                 # Even partial fill triggers hedge for that amount in real bot, 
                 # but for test we look for full
                 print(f"🎯 PARTIAL FILL DETECTED! (Filled: {filled_size})")
                 filled = True
                 break

            await asyncio.sleep(2)
            if int(time.time() - start_time) % 30 == 0:
                print(f"   Still waiting... ({int(time.time() - start_time)}s)")
                
        if filled:
            # EXECUTE HEDGE ON EXTENDED
            print(f"🚨 EXECUTING HEDGE ON EXTENDED (SELL {size} {e_sym})...")
            h_res = await ext.place_market_order(e_sym, "SELL", size)
            print(f"✅ HEDGE RESULT: {h_res}")
        else:
            print("⏳ Timeout reached. Cancelling order.")
            await grvt.cancel_order(order_id=order_id)
            print("✅ Order Cancelled.")
            
    except Exception as e:
        print(f"💥 Error during monitoring: {e}")
        await grvt.cancel_order(order_id=order_id)
    finally:
        await grvt.close()
        await ext.close()
        print("\n✨ Test Complete.")

if __name__ == "__main__":
    asyncio.run(run_test())
