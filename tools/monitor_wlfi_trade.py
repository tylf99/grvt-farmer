import asyncio
import time
import logging
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.config import settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

async def monitor_wlfi():
    order_id = "13152779024937346993" # Client ID or Order ID from logs
    asset = "WLFI"
    duration = 600 # 10 minutes
    
    print(f"🕵️ MONITORING WLFI TRADE: {order_id}")
    print(f"📡 Environment: {settings.ENV}")
    
    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    start_time = time.time()
    last_filled = 0.0
    
    try:
        while time.time() - start_time < duration:
            # Check GRVT Status
            # The UI log showed it as a tracking ID.
            # We try both fields just in case it's a client ID
            status = await grvt.get_order(client_order_id=order_id)
            if "error" in status:
                # Try as order_id
                status = await grvt.get_order(order_id=order_id)
                
            state = status.get("status", "UNKNOWN")
            current_filled = float(status.get("filled_size", 0))
            
            elapsed = int(time.time() - start_time)
            print(f"[{elapsed}s] Status: {state} | Filled: {current_filled}")
            
            if current_filled > last_filled:
                delta = current_filled - last_filled
                print(f"🔥 FILL DETECTED: {delta} {asset}")
                # Real bot would hedge here. We just monitor.
                last_filled = current_filled
            
            if state in ["FILLED", "CANCELLED", "REJECTED"]:
                print(f"🏁 Monitoring Finished Early. Final Status: {state}")
                break
                
            await asyncio.sleep(10) # Log every 10s to avoid spamming the user too much
            
    except Exception as e:
        print(f"💥 Monitor Error: {e}")
    finally:
        await grvt.close()
        await ext.close()
        print("✨ 10-Minute Observation Period Ended.")

if __name__ == "__main__":
    asyncio.run(monitor_wlfi())
