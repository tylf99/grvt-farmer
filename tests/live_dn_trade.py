import asyncio
import logging
import sys
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.strategy.delta_neutral import DeltaNeutralStrategy
from dnaf.storage.db import TradeLogger
from pysdk import grvt_raw_types as types

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

async def test_dn_pair_trade():
    logger.info("Initializing DN Pair Trade Test...")
    
    # Init clients
    grvt_auth = GRVTAuth()
    grvt_client = GRVTClient(grvt_auth)
    
    ext_auth = ExtendedAuth()
    ext_client = ExtendedClient(ext_auth)
    
    trade_logger = TradeLogger()
    await trade_logger.init_db()
    
    strategy = DeltaNeutralStrategy(grvt_client, ext_client, trade_logger)
    
    # Select Pair
    grvt_inst = "ETH_USDT_Perp"
    ext_market = "ETH-USD"
    
    # Get current price from GRVT orderbook
    await grvt_client._ensure_instruments()
    ob = await grvt_client.raw_client.orderbook_levels_v1(
        types.ApiOrderbookLevelsRequest(instrument=grvt_inst, depth=10)
    )
    if hasattr(ob, "result") and ob.result.asks:
        best_ask = Decimal(ob.result.asks[0].price)
        logger.info(f"Current GRVT Best Ask: {best_ask}")
        # Set price at best ask to force taker fill for test
        maker_price = best_ask
    else:
        # Fallback to Extended mark + $5
        await ext_client._ensure_markets()
        market_info = ext_client.markets_dict.get(ext_market)
        mark_price = market_info.market_stats.mark_price
        maker_price = round(mark_price + Decimal("5"), 2)
        
    size = "0.01" # Smallest size
    logger.info(f"Targeting GRVT TAKER BUY at {maker_price}")
    
    # Run strategy
    result = await strategy.execute_pair_trade(
        grvt_instrument=grvt_inst,
        ext_market=ext_market,
        side="BUY",
        size=size,
        grvt_price=str(maker_price),
        post_only=False # Allow taker fill
    )
    
    logger.info(f"Final Result: {result}")

if __name__ == "__main__":
    asyncio.run(test_dn_pair_trade())
