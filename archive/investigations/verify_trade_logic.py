import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.alerts.telegram import TelegramAlerts

# Mocking the DNAFTerminal enough to run execute_atomic_trade
class MockApp:
    def __init__(self):
        self.grvt = None
        self.ext = None
        self.db = None
        self.telegram = None
        
    def log_msg(self, msg):
        print(f"[LOG] {msg}")

async def run_verification():
    load_dotenv()
    app = MockApp()
    app.grvt = GRVTClient(GRVTAuth())
    app.ext = ExtendedClient(ExtendedAuth())
    app.db = TradeLogger()
    app.telegram = TelegramAlerts()
    
    # We need to import the method from cli_terminal
    # Path: /root/grvt-farmer/cli_terminal.py
    # Since we can't easily import a class from a script running as main,
    # let's just copy the logic here for a pure functional test of the HARDENED logic.
    
    # --- HARDENED execute_atomic_trade LOGIC (copied from cli_terminal.py) ---
    async def execute_atomic_trade(asset, size_usd, direction):
        ticker = await app.grvt.get_ticker(f"{asset}_USDT_Perp")
        price = ticker['last_price']
        if price == 0:
            print("❌ Price is 0, aborting.")
            return

        size_token = size_usd / price
        g_step = await app.grvt.get_instrument_precision(f"{asset}_USDT_Perp")
        e_step = await app.ext.get_instrument_precision(f"{asset}-USD")
        
        if g_step > 0:
            import math
            size_token = round(size_token / g_step) * g_step
            g_decimals = max(0, int(-math.log10(g_step))) if g_step < 1 else 0
            size_token = round(size_token, g_decimals)
            
        print(f"Initiating: {asset} {size_token} @ ${price}")
        
        # 2. Place Maker on GRVT
        side = "BUY" if "LONG_GRVT" in direction else "SELL"
        limit_price = ticker.get('bid') if side == "BUY" else ticker.get('ask')
        if not limit_price: limit_price = price

        print(f"Placing GRVT Maker {side} {size_token} @ ${limit_price}...")
        res_g = await app.grvt.place_limit_order(f"{asset}_USDT_Perp", side, str(size_token), str(limit_price), post_only=True)
        if "error" in str(res_g).lower():
            print(f"❌ GRVT Order Failed: {res_g}")
            return
            
        order_id = res_g.get('order_id')
        client_oid = res_g.get('client_order_id')
        tracking_id = order_id if (order_id and order_id != "0x00") else client_oid
        
        print(f"Order {tracking_id} active. Monitoring for fill...")
        filled_size = 0.0
        
        while True:
            await asyncio.sleep(2)
            status = await app.grvt.get_order(order_id=order_id, client_order_id=client_oid)
            current_filled = float(status.get('filled_size', 0))
            order_status = status.get('status', 'OPEN')
            
            print(f"Status: {order_status} | Filled: {current_filled}/{size_token}")

            if current_filled > filled_size:
                fill_delta = current_filled - filled_size
                print(f"🔥 FILL DETECTED: {fill_delta}")
                
                # DB LOG PENDING
                trade_id = await app.db.log_trade(
                    pair=asset,
                    grvt_id=order_id,
                    ext_id="HEDGING...",
                    side=side,
                    size=float(fill_delta),
                    p_grvt=float(limit_price),
                    p_ext=0.0,
                    delta=0.0, 
                    status="PENDING_HEDGE"
                )
                
                filled_size = current_filled
                hedge_side = "SELL" if side == "BUY" else "BUY"
                
                h_size = fill_delta
                if e_step > 0:
                    import math
                    h_size = round(h_size / e_step) * e_step
                    e_decimals = max(0, int(-math.log10(e_step))) if e_step < 1 else 0
                    h_size = round(h_size, e_decimals)
                
                # RETRY LOOP
                max_retries = 3 # Shorter for this script
                for attempt in range(max_retries):
                    try:
                        print(f"Hedging {h_size} on EXT (Attempt {attempt+1})...")
                        res_e = await app.ext.place_market_order(f"{asset}-USD", hedge_side, str(h_size))
                        ext_oid = res_e.get('order_id') or res_e.get('id', 'unknown')
                        await app.db.update_trade_status(trade_id, "COMPLETE", ext_order_id=ext_oid)
                        print(f"✅ HEDGE SUCCESS: {ext_oid}")
                        
                        # Notifications AFTER execution
                        await app.telegram.send_message(f"🎯 **VERIFICATION FILL**: {fill_delta} {asset} on GRVT.\n🔵 **Hedged** on EXT: {hedge_side} {h_size:.4f}")
                        break
                    except Exception as e:
                        print(f"⚠️ Hedge failed: {e}")
                        if attempt == max_retries -1:
                            errMsg = f"🚨 **CRITICAL HEDGE FAILURE**: {asset}\nFill: {fill_delta} {asset}\nError: {e}\nPOSITION IS NAKED!"
                            await app.telegram.send_message(errMsg)
                            print("🚨 CRITICAL FAILURE after retries.")
                        else:
                            await asyncio.sleep(1)
            
            if current_filled >= size_token or order_status in ["FILLED", "CANCELLED", "REJECTED"]:
                break
        
        await asyncio.sleep(2) # Buffer
        print("✅ Verification Run Complete.")

    # Run it
    asset = "BERA"
    size_usd = 50.0
    direction = "SHORT_GRVT_LONG_EXT"
    await execute_atomic_trade(asset, size_usd, direction)

if __name__ == "__main__":
    asyncio.run(run_verification())
