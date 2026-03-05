import asyncio
import logging
from decimal import Decimal
from typing import Dict, Any, Optional
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger

logger = logging.getLogger(__name__)

class DeltaNeutralStrategy:
    def __init__(self, grvt_client: GRVTClient, ext_client: ExtendedClient, trade_logger: TradeLogger):
        self.grvt_client = grvt_client
        self.ext_client = ext_client
        self.trade_logger = trade_logger

    async def execute_pair_trade(
        self, 
        grvt_instrument: str, 
        ext_market: str, 
        side: str, 
        size: str, 
        grvt_price: str,
        post_only: bool = True
    ) -> Dict[str, Any]:
        """
        Executes a delta-neutral pair trade.
        1. Place Maker order on GRVT.
        2. Monitor fill.
        3. Place Taker order on Extended to hedge.
        """
        logger.info(f"Starting DN Pair Trade: GRVT {side} {size} @ {grvt_price} on {grvt_instrument}")
        
        # Determine Extended side (opposite of GRVT)
        ext_side = "SELL" if side.upper() in ["BUY", "LONG"] else "BUY"
        
        # 1. Place GRVT Maker Order
        grvt_order = await self.grvt_client.place_limit_order(
            instrument_name=grvt_instrument,
            side=side,
            size=size,
            price=grvt_price,
            post_only=post_only
        )
        
        if "error" in grvt_order:
            logger.error(f"GRVT Order Failed: {grvt_order['error']}")
            return {"status": "FAILED", "leg": "GRVT", "error": grvt_order["error"]}
        
        grvt_order_id = grvt_order.get("order_id")
        # Client order ID is safer for tracking immediately
        grvt_client_id = None
        if "metadata" in grvt_order:
            metadata = grvt_order["metadata"]
            grvt_client_id = metadata.client_order_id if hasattr(metadata, "client_order_id") else metadata.get("client_order_id")
            
        logger.info(f"GRVT Maker Order Placed. ClientID: {grvt_client_id}, OrderID: {grvt_order_id}")
        
        filled_size = Decimal("0")
        avg_fill_price = Decimal("0")
        logger.info(f"Waiting for fill on GRVT order {grvt_client_id}...")
        
        # Polling loop (max 30s for test)
        for i in range(15):
            await asyncio.sleep(2)
            try:
                order_status = await self.grvt_client.get_order(client_order_id=grvt_client_id)
                if "error" in order_status:
                    logger.warning(f"Error fetching order status: {order_status['error']}")
                    continue
                
                state = order_status.get("state")
                if not state:
                    logger.warning("Order status response missing state.")
                    continue
                    
                status = str(getattr(state, "status", ""))
                
                # Check for fills (traded_size is a list of strings for multi-leg)
                traded_sizes = getattr(state, "traded_size", ["0"])
                if traded_sizes and Decimal(str(traded_sizes[0])) > 0:
                    filled_size = Decimal(str(traded_sizes[0]))
                    avg_fill_prices = getattr(state, "avg_fill_price", ["0"])
                    avg_fill_price = Decimal(str(avg_fill_prices[0]))
                    logger.info(f"GRVT Fill Detected: {filled_size} @ {avg_fill_price} (Status: {status})")
                    
                if "FILLED" in status and "PARTIALLY" not in status:
                    logger.info(f"GRVT Order Fully Filled.")
                    break
                elif "REJECTED" in status or "CANCELLED" in status:
                    logger.warning(f"GRVT Order ended with status: {status}")
                    break
                    
            except Exception as e:
                logger.warning(f"Error polling GRVT fill: {e}")
                
        if filled_size <= 0:
            logger.warning("GRVT Order not filled within timeout. Cancelling...")
            await self.grvt_client.cancel_order(client_order_id=grvt_client_id)
            return {"status": "CANCELLED", "reason": "TIMEOUT"}

        # 3. Hedge on Extended
        logger.info(f"Hedging {filled_size} on Extended {ext_market} Side: {ext_side}")
        ext_order = await self.ext_client.place_market_order(
            market_name=ext_market,
            side=ext_side,
            size=str(filled_size)
        )
        
        if "error" in ext_order:
            logger.critical(f"EXTENDED HEDGE FAILED! UNHEDGED POSITION: {filled_size}")
            # Log to DB as CRITICAL/UNHEDGED
            await self.trade_logger.log_trade(
                pair=f"{grvt_instrument}/{ext_market}",
                grvt_id=str(grvt_order_id),
                ext_id="FAILED",
                side=side,
                size=float(filled_size),
                p_grvt=float(avg_fill_price),
                p_ext=0.0,
                delta=float(filled_size),
                status="UNHEDGED_CRITICAL"
            )
            return {"status": "PARTIAL_FAIL", "error": ext_order["error"], "filled_grvt": str(filled_size)}

        ext_order_id = ext_order.get("id")
        ext_price = 0.0
        ext_size = 0.0
        
        # Extended SDK response parsing
        if "price" in ext_order:
             ext_price = float(ext_order["price"])
        if "amount_of_synthetic" in ext_order:
             ext_size = float(ext_order["amount_of_synthetic"])
        
        # Calculate Delta Drift
        # If we went Long 1.0 on GRVT, we should have Shorted 1.0 on Extended.
        # Net Delta = GRVT_Signed_Size + EXT_Signed_Size
        grvt_signed = float(filled_size) if side.upper() in ["BUY", "LONG"] else -float(filled_size)
        ext_signed = -float(ext_size) if ext_side == "SELL" else float(ext_size)
        net_delta = grvt_signed + ext_signed
        
        status = "SUCCESS"
        if abs(net_delta) > 0.00001:
            status = "IMBALANCED"
            logger.warning(f"Hedge Imbalance Detected! Net Delta: {net_delta}")

        # 4. Success Logging
        await self.trade_logger.log_trade(
            pair=f"{grvt_instrument}/{ext_market}",
            grvt_id=str(grvt_order_id),
            ext_id=str(ext_order_id),
            side=side,
            size=float(filled_size),
            p_grvt=float(avg_fill_price),
            p_ext=ext_price,
            delta=net_delta,
            status=status
        )
        
        logger.info(f"DN Pair Trade Complete. Status: {status}. GRVT: {filled_size} | EXT: {ext_size}")
        return {
            "status": status,
            "size": str(filled_size),
            "grvt_price": str(avg_fill_price),
            "ext_price": str(ext_price),
            "grvt_id": grvt_order_id,
            "ext_id": ext_order_id
        }
