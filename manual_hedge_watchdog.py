import asyncio
import logging
import json
import time
from typing import Dict, Any, Optional
from dnaf.config import settings
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from dnaf.storage.db import TradeLogger

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("ManualHedgeWatchdog")

class ManualHedgeWatchdog:
    """
    [DORMANT] - This script is preserved for future usage but currently DISABLED.
    All active hedging logic has been commented out to prevent feedback loops.
    
    Purpose: Legacy manual hedge listener that monitors GRVT fills and hedges on EXT.
    State: DISABLED (Last updated 2026-02-27)
    """
    def __init__(self, env: str = "testnet"):
        self.grvt_auth = GRVTAuth(env=env)
        self.ext_auth = ExtendedAuth(env=env)
        self.grvt = GRVTClient(self.grvt_auth)
        self.ext = ExtendedClient(self.ext_auth)
        self.storage = TradeLogger()
        self.active_pairs = set()
        self.running = False

    async def start(self):
        """Starts the watchdog monitoring loop (Now Passive)."""
        logger.info("🛡️ Manual Hedge Watchdog starting in PASSIVE/DISABLED mode.")
        self.running = True
        await self.storage.init_db()
        await self._run_loop()

    async def _run_loop(self):
        """Main listening loop."""
        while self.running:
            try:
                # 1. Connect to GRVT Private Streams
                await self.grvt.stream_manager.start_private()
                
                # 2. Subscribe to Fills
                await self.grvt.stream_manager.ws_client.subscribe(
                    "fill", 
                    self._on_fill_message
                )
                
                logger.info("✅ Watchdog connected and listening for fills (PASSIVE).")
                
                while self.running:
                    await asyncio.sleep(1)
                    
            except Exception as e:
                logger.error(f"Watchdog Loop Error: {e}")
                await asyncio.sleep(5)

    async def _on_fill_message(self, msg: Dict[str, Any]):
        """Handles incoming fill messages from GRVT."""
        try:
            data = msg.get("data") or msg.get("feed", {})
            if not data:
                return

            # Extract details
            order_id = data.get("order_id")
            client_id = data.get("client_order_id")
            asset = data.get("instrument", "").split("_")[0]
            side = data.get("side", "").upper()
            size = float(data.get("size", 0))
            price = float(data.get("price", 0))

            if not order_id:
                return

            logger.info(f"🔍 Observed GRVT Fill: {asset} {side} {size} @ {price} (ID: {order_id})")
            
            # Use 2.5s yield to ensure DB has committed any bot trade locks
            await asyncio.sleep(2.5)
            
            # Check if this trade is already tracked/hedged by the bot
            # This is the PRIMARY lock that prevents duplicate fills
            is_bot_trade = await self.storage.check_grvt_id_exists(order_id, client_id=client_id)
            
            if is_bot_trade:
                logger.info(f"🛡️ Ignoring Bot-Originated Trade: {order_id}")
                return

            # If we reach here, it's a MANUAL trade (from UI or other source)
            await self._process_manual_fill(asset, side, size, price, order_id, client_id)

        except Exception as e:
            logger.error(f"Error processing fill: {e}")

    async def _process_manual_fill(self, asset: str, side: str, size: float, price: float, order_id: str, client_id: Optional[str]):
        """
        [DISABLED] - Original logic preserved in comments.
        Hedges manual GRVT fills on the Extended exchange.
        """
        logger.warning(f"🚨 MANUAL FILL DETECTED: {asset} {side} {size} (ID: {order_id})")
        logger.warning(">> ACTIVE HEDGING IS CURRENTLY DISABLED. NO ACTION TAKEN.")
        
        # --- ORIGINAL LOGIC (COMMENTED OUT) ---
        """
        hedge_side = "SELL" if side == "BUY" else "BUY"
        logger.info(f"💊 Executing Manual Hedge: {asset} {hedge_side} {size} on EXT...")
        
        try:
            # 1. Log the trade as 'MANUAL_HEDGE_PENDING'
            await self.storage.log_trade(
                pair=asset,
                grvt_id=order_id,
                ext_id="HEDGING",
                side=side,
                size=size,
                p_grvt=price,
                p_ext=0.0,
                delta=0.0,
                status="MANUAL_HEDGE_PENDING",
                client_id=client_id
            )
            
            # 2. Execute on Extended
            # res = await self.ext.execute_market_order_smart(f"{asset}-USD", hedge_side, size)
            # if res.get("success"):
            #     logger.info(f"✅ Manual Hedge Success: {asset}")
            # else:
            #     logger.error(f"❌ Manual Hedge Failed: {res}")
        except Exception as e:
            logger.error(f"Manual Hedge Execution Error: {e}")
        """
        pass

if __name__ == "__main__":
    import os
    env = os.getenv("DNAF_ENV", "testnet")
    watchdog = ManualHedgeWatchdog(env=env)
    asyncio.run(watchdog.start())
