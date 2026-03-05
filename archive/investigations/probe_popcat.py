import asyncio
import logging
import json
from dnaf.config import settings
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)

async def probe_popcat():
    print("--- FORENSIC: POPCAT TRADE ANALYSIS ---")
    
    # Init Clients
    g_auth = GRVTAuth(
        api_key=settings.grvt_active_api_key,
        account_id=settings.grvt_active_subaccount,
        env=settings.ENV
    )
    e_auth = ExtendedAuth(
        api_key=settings.ext_active_api_key,
        stark_key=settings.ext_active_stark,
        vault_id=settings.ext_active_vault,
        env=settings.ENV
    )
    
    grvt = GRVTClient(g_auth)
    ext = ExtendedClient(e_auth)
    
    try:
        # GET GRVT FILLS
        print("\n[GRVT] Fetching ALL POPCAT fills...")
        req = types.ApiFillHistoryRequest(
            sub_account_id=settings.grvt_active_subaccount,
            limit=50  # Should be enough for recent trade
        )
        g_fills = await grvt.raw_client.fill_history_v1(req)
        
        grvt_data = []
        if g_fills.result:
            for f in g_fills.result:
                if "POPCAT" in f.instrument:
                    ts = int(f.event_time) / 1_000_000_000
                    dt = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
                    is_buy = f.is_buyer
                    side = "BUY" if is_buy else "SELL"
                    # Calculate Fee
                    try:
                        fee = float(f.fee or 0)
                    except:
                        fee = 0.0
                    
                    grvt_data.append({
                        "platform": "GRVT",
                        "time": dt,
                        "side": side,
                        "size": float(f.size or 0),
                        "price": float(f.price or 0),
                        "fee": fee,
                        "id": f.order_id
                    })
        
        # GET EXT TRADES
        print("\n[EXT] Fetching ALL POPCAT trades...")
        e_trades = await ext.get_trades(limit=50)
        
        ext_data = []
        for t in e_trades:
            # Handle standardized dict or object
            # (Assuming my recent fix in risk.py is correct, I'll use dict access here if get_trades returns dicts, 
            # which it seems to do based on previous probe)
            market = t.get('market', '')
            if "POPCAT" in market:
                ts = int(t.get('created_time', 0)) / 1000
                dt = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
                side = t.get('side', '').upper() # BUY/SELL
                qty = float(t.get('qty', 0) or t.get('size', 0) or 0)
                price = float(t.get('price', 0) or 0)
                fee = float(t.get('fee', 0) or 0)
                
                ext_data.append({
                    "platform": "EXT",
                    "time": dt,
                    "side": side,
                    "size": qty,
                    "price": price,
                    "fee": fee,
                    "id": t.get('id')
                })

        # --- ANALYSIS ---
        all_tx = sorted(grvt_data + ext_data, key=lambda x: x['time'])
        
        print("\n--- CHRONOLOGICAL TIMELINE ---")
        grvt_pnl = 0.0
        ext_pnl = 0.0
        total_fees = 0.0
        
        # Simple FIFO matching logic isn't perfect but good for estimates
        # Just print raw first
        for tx in all_tx:
            print(f"[{tx['time']}] {tx['platform']} {tx['side']} {tx['size']} @ {tx['price']:.6f} (Fee: ${tx['fee']:.4f})")
            total_fees += tx['fee']

        print(f"\nTotal Fees Paid: ${total_fees:.4f}")

    except Exception as e:
        print(f"Error: {e}")
    finally:
        await grvt.close()
        await ext.close()

if __name__ == "__main__":
    asyncio.run(probe_popcat())
