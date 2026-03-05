import asyncio
import os
import sys
import math
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def induce_failure():
    try:
        grvt = GRVTClient(GRVTAuth())
        ticker = await grvt.get_ticker("POPCAT_USDT_Perp")
        price = ticker["last_price"]
        tick_size = await grvt.get_instrument_tick_size("POPCAT_USDT_Perp")
        
        print(f"Current POPCAT price: {price}, tick size: {tick_size}")
        
        # Quantize price
        target_price = price * 1.05
        quantized_price = round(target_price / tick_size) * tick_size
        p_decimals = max(0, int(-math.log10(tick_size))) if tick_size < 1 else 0
        final_price = format(quantized_price, f'.{p_decimals}f')
        
        print(f"Placing naked BUY 1000 POPCAT on GRVT @ {final_price}...")
        res = await grvt.place_limit_order(
            instrument_name="POPCAT_USDT_Perp",
            side="BUY",
            size="1000",
            price=final_price,
            post_only=False
        )
        print(f"Result: {res}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(induce_failure())
