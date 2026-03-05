import asyncio
import logging
import json
from dnaf.config import settings
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger("DEEP_DIVE")

async def run_deep_dive():
    print(f"\n🕵️‍♀️ STARTING DEEP DIVE INVESTIGATION (ENV: {settings.ENV})")
    print("==================================================")
    
    # 1. Initialize Clients
    try:
        g_auth = GRVTAuth(
            api_key=settings.grvt_active_api_key,
            account_id=settings.grvt_active_subaccount,
            env=settings.ENV
        )
        # FORCE VAULT 107928 to test "Split Vault" theory
        target_vault = "107928"
        print(f"⚠️ FORCING VAULT ID: {target_vault} (ignoring config {settings.ext_active_vault})")
        
        e_auth = ExtendedAuth(
            api_key=settings.ext_active_api_key,
            stark_key=settings.ext_active_stark,
            vault_id=target_vault,
            env=settings.ENV
        )
        
        grvt = GRVTClient(g_auth)
        ext = ExtendedClient(e_auth)
        
        # Monkey patch _ensure_markets to prevent auto-correct revert
        async def no_op():
            pass
        ext._ensure_markets = no_op
        
    except Exception as e:
        print(f"❌ CRITICAL INIT FAILURE: {e}")
        return

    # 2. GRVT Deep Dive
    print("\n[GRVT ANALYSIS]")
    print(f"Target Sub-Account: {settings.grvt_active_subaccount}")
    
    # 2.1 Check Open Orders (maybe it's sitting there?)
    print("  > Open Orders (All):")
    try:
        # Removed 'instrument' arg which caused error
        req = types.ApiOpenOrdersRequest(
            sub_account_id=settings.grvt_active_subaccount
        )
        open_orders = await grvt.raw_client.open_orders_v1(req)
        
        target_id_int = 1334447865247616589787188014898112241
        
        if hasattr(open_orders, 'result') and open_orders.result:
            found_target = False
            for o in open_orders.result:
                is_target = False
                try:
                    if int(o.order_id, 16) == target_id_int:
                        is_target = True
                        found_target = True
                except:
                    pass
                
                prefix = "🌟 MATCH FOUND" if is_target else "   "
                print(f" {prefix} OPEN: {o.instrument} | ID: {o.order_id} | Size: {o.size} | Price: {o.limit_price}")
                
            if not found_target:
                print("    - Target order not found in Open Orders.")
        else:
            print("    - No open orders found.")
    except Exception as e:
        print(f"    - Error checking open orders: {e}")

    # 2.2 Check Order History (maybe it was filled or cancelled?)
    # 2.2 Check Order History (maybe it was filled or cancelled?)
    print("  > Order History (Last 1000):")
    try:
        req = types.ApiOrderHistoryRequest(
            sub_account_id=settings.grvt_active_subaccount,
            limit=1000
        )
        hist = await grvt.raw_client.order_history_v1(req)
        
        target_id_int = 1334447865247616589787188014898112241
        
        if hasattr(hist, 'result') and hist.result:
            found_mega = False
            
            for o in hist.result:
                is_target = False
                try:
                    if int(o.order_id, 16) == target_id_int:
                        is_target = True
                except:
                    pass
                
                if "MEGA" in o.instrument or is_target:
                    found_mega = True
                    prefix = "🌟 MATCH FOUND" if is_target else "   "
                    
                    reason_msg = ""
                    if is_target:
                         # Try to extract cancel reason if available
                         r = getattr(o, 'cancel_reason', None)
                         if r: reason_msg = f" | REASON: {r}"
                    
                    print(f" {prefix} HISTORY: {o.instrument} | Status: {o.state.status}{reason_msg} | ID: {o.order_id}")
                    if is_target:
                        print("      !!! THIS IS THE MISSING ORDER !!!")
                        print(f"      Target Details: {o}")
                        
            if not found_mega:
                print("    - No MEGA orders found in last 1000.")
        else:
            print("    - Empty history.")
    except Exception as e:
        print(f"    - Error checking order history: {e}")

    # 2.3 Check Fill History (maybe it was filled?)
    print("  > Fill History (Last 20):")
    try:
        from datetime import datetime
        req = types.ApiFillHistoryRequest(
            sub_account_id=settings.grvt_active_subaccount,
            limit=50
        )
        fills = await grvt.raw_client.fill_history_v1(req)
        if hasattr(fills, 'result') and fills.result:
            found_mega = False
            for f in fills.result:
                if "MEGA" in f.instrument:
                    found_mega = True
                    ts = int(f.event_time) / 1_000_000_000
                    ts = int(f.event_time) / 1_000_000_000
                    dt = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
                    is_buy = f.is_buyer
                    side = "BUY" if is_buy else "SELL"
                    
                    # Highlight the user's specific order OR TRADE ID
                    target_id_int = 1334447865247616589787188014898112241
                    is_target = False
                    try:
                        # Check Order ID (hex)
                        if int(f.order_id, 16) == target_id_int:
                            is_target = True
                        # Check Trade ID (usually matches order id format or int)
                        # Try hex parsing for trade_id if it's hex, or raw
                        if f.trade_id and int(f.trade_id, 16) == target_id_int:
                            is_target = True
                            print("      !!! MATCHED ON TRADE ID !!!")
                    except:
                        pass
                        
                    prefix = "🌟 MATCH FOUND" if is_target else "   "
                    print(f" {prefix} [{dt}] {side} {f.instrument} | Size: {f.size} | Price: {f.price}")
                    print(f"      > Order ID: {f.order_id} | Trade ID: {f.trade_id}")
                    if is_target:
                        print("      !!! THIS IS THE MISSING ITEM !!!")
            if not found_mega:
                print("    - No MEGA fills found.")
        else:
            print("    - Empty fill history.")
    except Exception as e:
        print(f"    - Error checking fill history: {e}")

    # 3. EXT Deep Dive
    print("\n[EXT ANALYSIS]")
    print(f"Target Vault (Config): {settings.ext_active_vault}")
    print(f"Target Vault (Actual): {e_auth.vault_id}")
    
    # 3.0 Check Current Positions
    print("  > Current Positions:")
    try:
        pos_resp = await ext.get_positions()
        positions = pos_resp.get("positions", [])
        if positions:
            for p in positions:
                print(f"    - POSITION: {p.get('market')} | Size: {p.get('size')} | UPL: {p.get('unrealised_pnl')}")
        else:
            print("    - (No open positions found)")
    except Exception as e:
        print(f"    - Error checking positions: {e}")

    # 3.1 Check Open Orders
    print("  > Open Orders:")
    try:
        # EXT SDK doesn't have get_orders exposed easily or at all on this client version
        print("    - (Skipping Open Orders check due to SDK limitation)")
    except Exception as e:
        print(f"    - Error checking open orders: {e}")

    # 3.2 Check Trade History
    print("  > Trade History (Last 20):")
    try:
        trades = await ext.get_trades(limit=20)
        found_mega = False
        for t in trades:
            if "MEGA" in t.get('market', ''):
                found_mega = True
                ts = int(t.get('created_time', 0)) / 1000
                dt = datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M:%S')
                size = t.get('size')
                if size is None:
                    print(f"    - ⚠️ RAW DUMP: {t}")
                print(f"    - [{dt}] {t.get('side')} {t.get('market')} | Size: {size}")
        if not found_mega:
            print("    - No MEGA trades found in last 20.")
    except Exception as e:
        print(f"    - Error checking trade history: {e}")

    await grvt.close()
    await ext.close()
    print("\n==================================================")
    print("🕵️‍♀️ DEEP DIVE COMPLETE")

if __name__ == "__main__":
    asyncio.run(run_deep_dive())
