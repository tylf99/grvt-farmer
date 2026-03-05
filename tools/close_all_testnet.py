import asyncio
import logging
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.config import settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def close_all():
    print(f"🧹 STARTING TESTNET PURGE (Environment: {settings.ENV})")
    if settings.ENV != "testnet":
        print("❌ ABORTING: ENV is not 'testnet'. Safety first!")
        return

    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    # 1. Close GRVT Positions
    print("\n🔍 Checking GRVT Positions...")
    try:
        g_pos = await grvt.get_positions()
        if not g_pos:
            print("✅ No active positions on GRVT.")
        for p in g_pos:
            # Handle dict access
            try:
                # Based on SDK, it might be nested or flat in __dict__
                inst_info = p.get('instrument_info')
                if inst_info:
                    # It might be an object or a dict
                    if hasattr(inst_info, 'instrument_name'):
                        symbol = inst_info.instrument_name
                    else:
                        symbol = inst_info.get('instrument_name')
                else:
                    symbol = p.get('instrument_name')
                
                size = float(p.get('size', 0))
                
                if symbol and size != 0:
                    print(f"🚨 Closing GRVT {symbol} (Size: {size})...")
                    res = await grvt.close_position(symbol)
                    print(f"✅ GRVT Close Result: {res}")
            except Exception as e:
                print(f"❌ Error parsing GRVT position: {e}. Data: {p}")
                
    except Exception as e:
        print(f"❌ Failed to fetch GRVT positions: {e}")

    # 2. Close Extended Positions
    print("\n🔍 Checking Extended Positions...")
    try:
        e_resp = await ext.get_positions()
        e_pos = e_resp.get("positions", [])
        if not e_pos:
            print("✅ No active positions on Extended.")
        for p in e_pos:
            symbol = p.get('market')
            size = float(p.get('size', 0))
            side = p.get('side', 'LONG').upper()
            if size != 0:
                print(f"🚨 Closing Extended {symbol} ({side} {size})...")
                close_side = "SELL" if side == "LONG" or side == "BUY" else "BUY"
                try:
                    res = await ext.place_market_order(symbol, close_side, str(size))
                    print(f"✅ Extended Close Result: {res}")
                except Exception as e:
                    print(f"❌ Failed to close Extended {symbol}: {e}")
    except Exception as e:
        print(f"❌ Failed to fetch Extended positions: {e}")

    await grvt.close()
    await ext.close()
    print("\n✨ Purge Complete.")

if __name__ == "__main__":
    asyncio.run(close_all())
