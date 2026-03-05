import asyncio
import os
import os
os.environ["DNAF_ENV"] = "mainnet"
import sys
from datetime import datetime

# Setup paths
sys.path.append("/root/grvt-farmer")

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.monitor.reconciler import DBReconciler

async def manual_backfill():
    env = "mainnet"
    grvt_auth = GRVTAuth(env=env)
    ext_auth = ExtendedAuth(env=env)
    
    grvt = GRVTClient(grvt_auth)
    ext = ExtendedClient(ext_auth)
    db = TradeLogger()
    
    await db.init_db()
    
    print("📜 Starting manual deep backfill (limit=200)...")
    
    # 1. Fetch current DB trades to avoid duplicates
    existing_trades = await db.get_trades(limit=1000)
    existing_grvt_ids = {t["grvt_order_id"] for t in existing_trades if t["grvt_order_id"]}
    existing_ext_ids = {t["ext_order_id"] for t in existing_trades if t["ext_order_id"]}

    # 2. Audit Current Positions
    print("Auditing positions...")
    grvt_positions = await grvt.get_positions()
    ext_positions_raw = await ext.get_positions()
    ext_positions = ext_positions_raw.get("positions", [])

    active_instruments = set()
    for p in grvt_positions:
        active_instruments.add(p.get("instrument"))
    for p in ext_positions:
        active_instruments.add(f"{p.get('market').split('-')[0]}_USDT_Perp")

    print(f"Targeting {len(active_instruments)} active instruments: {active_instruments}")

    for inst in active_instruments:
        if not inst: continue
        print(f"\n🔍 Backfilling {inst}...")
        
        # Check GRVT
        grvt_trades = await grvt.get_trades(instrument=inst, limit=50)
        for t in grvt_trades:
            order_id = t.get("order_id")
            if order_id and order_id not in existing_grvt_ids:
                print(f"  ✅ Found missing GRVT trade: {order_id}")
                await db.log_trade(
                    pair=inst,
                    grvt_id=order_id,
                    ext_id="MANUAL",
                    side="BUY" if t.get("is_buying") else "SELL",
                    size=float(t.get("size") or 0),
                    p_grvt=float(t.get("price") or 0),
                    p_ext=0,
                    delta=0,
                    status="BACKFILLED"
                )
                existing_grvt_ids.add(order_id)

        # Check EXT
        ext_market = inst.split("_")[0] + "-USD"
        ext_trades = await ext.get_trades(market_name=ext_market, limit=50)
        for t in ext_trades:
            order_id = str(t.get("id") or t.get("order_id", ""))
            if order_id and order_id not in existing_ext_ids:
                print(f"  ✅ Found missing EXT trade: {order_id}")
                await db.log_trade(
                    pair=ext_market,
                    grvt_id="MANUAL",
                    ext_id=order_id,
                    side=t.get("side", "UNKNOWN"),
                    size=float(t.get("size") or 0),
                    p_grvt=0,
                    p_ext=float(t.get("price") or 0),
                    delta=0,
                    status="BACKFILLED"
                )
                existing_ext_ids.add(order_id)
            
    # Final check
    trades = await db.get_all_open_trades()
    print(f"Backfill complete. Current open trades in DB: {len(trades)}")
    for tr in trades:
        print(f"  - {tr['pair']}: {tr['timestamp']}")

if __name__ == "__main__":
    asyncio.run(manual_backfill())
