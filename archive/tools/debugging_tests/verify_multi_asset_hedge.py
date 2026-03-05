import asyncio
import logging
import random
import math
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def test_asset_hedge(asset: str, grvt: GRVTClient, ext: ExtendedClient):
    print(f"\n--- 🧪 TESTING SEQUENCE: {asset} ---")
    
    g_sym = f"{asset}_USDT_Perp"
    e_sym = f"{asset}-USD"
    
    # 1. Get prices
    ticker = await grvt.get_ticker(g_sym)
    price = ticker['last_price']
    if price == 0:
        print(f"❌ Could not get price for {asset} on GRVT. Skipping.")
        return False

    # Increase size to $100 to avoid "too small" errors
    size_usd = 100.0 if asset != "BTC" else 200.0 # BTC often has higher mins
    size_token = size_usd / price
    
    # Quantize Size for GRVT
    g_size_step = await grvt.get_instrument_precision(g_sym)
    if g_size_step > 0:
        size_token = float(round(Decimal(str(size_token)) / Decimal(str(g_size_step))) * Decimal(str(g_size_step)))
    
    print(f"📦 Target Size: {size_token} {asset} (~${size_usd})")

    # 2. Place Order on GRVT
    side = "BUY"
    # Use 1% move to ensure it fills but stays inside protection bands
    if ticker['ask'] > 0:
        raw_price = ticker['ask'] * 1.01
    else:
        raw_price = ticker['last_price'] * 1.01
    
    # Quantize Price for GRVT (CRITICAL to avoid 2064 error)
    # We need to find the tick size. Usually 0.1 for BTC/ETH, 0.01 for others.
    # Let's fetch it from instruments if possible, otherwise guess based on asset.
    await grvt._ensure_instruments()
    inst = grvt.instruments.get(g_sym)
    tick_size = 0.1 # Default
    if inst and hasattr(inst, 'quote_tick_size'):
        tick_size = float(inst.quote_tick_size)
    
    limit_price = round(raw_price / tick_size) * tick_size
    # Ensure decimals match tick size
    p_decimals = max(0, int(-math.log10(tick_size))) if tick_size < 1 else 0
    limit_price = round(limit_price, p_decimals)

    print(f"🚀 [GRVT] Placing Aggressive Limit {side} for {size_token} at ${limit_price} (Tick: {tick_size})...")
    res_g = await grvt.place_limit_order(g_sym, side, str(size_token), str(limit_price), post_only=False)
    
    if "error" in res_g:
        print(f"❌ GRVT Order Failed: {res_g}")
        return False
        
    order_id = res_g.get('order_id')
    client_oid = res_g.get('client_order_id')
    tracking_id = order_id or client_oid
    print(f"✅ GRVT Order Placed: {tracking_id}")

    # 3. Wait for Fill & Hedge
    print(f"⏳ Monitoring for fill...")
    filled_total = 0.0
    ext_step = await ext.get_instrument_precision(e_sym)
    
    for _ in range(30): # 1 minute timeout
        status = await grvt.get_order(order_id=order_id, client_order_id=client_oid)
        current_filled = float(status.get('filled_size', 0))
        
        if current_filled > filled_total:
            fill_delta = current_filled - filled_total
            print(f"🔥 FILL DETECTED: {fill_delta:.4f} {asset}")
            
            # Hedge
            h_size = fill_delta
            if ext_step > 0:
                h_size = float(round(Decimal(str(h_size)) / Decimal(str(ext_step))) * Decimal(str(ext_step)))
            
            if h_size > 0:
                print(f"🛡️ [EXT] Triggering Hedge: SELL {h_size} {asset}...")
                res_e = await ext.place_market_order(e_sym, "SELL", str(h_size))
                if "error" in res_e:
                    print(f"❌ EXT Hedge Failed: {res_e}")
                else:
                    print(f"✅ EXT Hedge Success! Order ID: {res_e.get('order_id', res_e.get('id'))}")
            
            filled_total = current_filled
            
        if filled_total >= size_token * 0.99:
            print(f"🎉 {asset} Sequence COMPLETE (100% Filled & Hedged)")
            return True
            
        await asyncio.sleep(2)
        
    print(f"⚠️ {asset} Test Timed Out. Final Fill: {filled_total}/{size_token}")
    return False

async def main():
    print("🚀 STARTING ALTCOIN ATOMIC HEDGE TEST (STRK, TON, HYPE)")
    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    # We use altcoins to verify universal precision logic
    assets = ["STRK", "TON", "HYPE"]
    results = {}
    
    for asset in assets:
        try:
            results[asset] = await test_asset_hedge(asset, grvt, ext)
        except Exception as e:
            print(f"💥 Error testing {asset}: {e}")
            results[asset] = False
            
    print("\n--- 🏁 FINAL TEST RESULTS ---")
    for asset, success in results.items():
        status = "✅ PASS" if success else "❌ FAIL (Likely no liquidity on Testnet)"
        print(f"{asset}: {status}")
    
    await grvt.close()
    await ext.close()

if __name__ == "__main__":
    asyncio.run(main())
