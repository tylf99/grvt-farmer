import asyncio
import logging
from typing import List, Dict, Any
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger

logger = logging.getLogger(__name__)

class DBReconciler:
    """
    Ensures local SQLite database matches exchange trade history.
    Detects manual trades or missing bot logs and backfills them.
    """
    def __init__(self, grvt_client: GRVTClient, ext_client: ExtendedClient, db: TradeLogger):
        self.grvt = grvt_client
        self.ext = ext_client
        self.db = db

    async def reconcile_trades(self):
        """
        Fetches latest trades from exchanges and ensures they exist in DB.
        """
        try:
            # 1. Fetch current DB trades to avoid duplicates
            existing_trades = await self.db.get_trades(limit=1000)
            existing_grvt_ids = {t["grvt_order_id"] for t in existing_trades if t["grvt_order_id"]}
            existing_ext_ids = {t["ext_order_id"] for t in existing_trades if t["ext_order_id"]}

            # 2. Audit Current Positions to perform targeted backfill
            grvt_positions = await self.grvt.get_positions()
            ext_positions_raw = await self.ext.get_positions()
            ext_positions = ext_positions_raw.get("positions", [])

            # Collect all active instruments
            active_instruments = set()
            for p in grvt_positions:
                active_instruments.add(p.get("instrument"))
            for p in ext_positions:
                active_instruments.add(f"{p.get('market').split('-')[0]}_USDT_Perp") # Normalize to GRVT format for search

            logger.info(f"🔍 Reconciler: Auditing {len(active_instruments)} active instruments for missing trades...")

            # 3. Targeted Backfill for active instruments
            for inst in active_instruments:
                if not inst: continue
                
                # Check GRVT Trades for this instrument
                grvt_trades = await self.grvt.get_trades(instrument=inst, limit=20)
                for t in grvt_trades:
                    order_id = t.get("order_id")
                    if order_id and order_id not in existing_grvt_ids:
                        logger.info(f"📜 Found missing GRVT trade for {inst}: {order_id}. Backfilling...")
                        await self.db.log_trade(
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
                        # Add to set to avoid duplicate processing in this loop
                        existing_grvt_ids.add(order_id)

                # Check EXT Trades for this instrument
                ext_market = inst.split("_")[0] + "-USD"
                ext_trades = await self.ext.get_trades(market_name=ext_market, limit=20)
                for t in ext_trades:
                    order_id = str(t.get("id") or t.get("order_id", ""))
                    if order_id and order_id not in existing_ext_ids:
                        logger.info(f"📜 Found missing EXT trade for {ext_market}: {order_id}. Backfilling...")
                        await self.db.log_trade(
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

        except Exception as e:
            logger.error(f"Reconciliation Failed: {e}")

    async def run_loop(self, interval: int = 3600):
        """
        Run reconciliation once an hour by default.
        """
        while True:
            await self.reconcile_trades()
            await asyncio.sleep(interval)
