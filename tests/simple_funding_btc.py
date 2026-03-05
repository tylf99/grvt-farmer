
import asyncio
import logging
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

# Configure minimal logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger("SimpleBTCStream")

async def main():
    logger.info("Initializing GRVT Client...")
    try:
        # 1. Auth & Connect
        auth = GRVTAuth()
        client = GRVTClient(auth)
        
        # Ensure auth is set up
        logger.info("Authenticating...")
        await client.get_account_summary()
        await asyncio.sleep(2) # Allow auth task to propagate
        
        # 2. Start Stream
        instrument = "BTC_USDT_Perp"
        logger.info(f"Starting Stream for {instrument}...")
        await client.stream_manager.start([instrument])
        
        # 3. Stream Loop
        logger.info("Streaming... (Press Ctrl+C to stop)")
        for i in range(20):
            # Get Funding RPC (Historical)
            # rate_data = await client.get_funding_rate(instrument)
            # if rate_data: ...

            # Get Ticker RPC (Comparison)
            import pysdk.grvt_raw_types as types
            # Ticker request
            ticker_resp = await client.raw_client.ticker_v1(types.ApiTickerRequest(instrument=instrument))
            if not isinstance(ticker_resp, dict) and hasattr(ticker_resp, 'result'):
                 t_res = ticker_resp.result
                 if isinstance(t_res, list) and len(t_res) > 0:
                     t_item = t_res[0]
                     # Log full ticker to find predicted rate
                     logger.info(f"🔍 TICKER PAYLOAD: {t_item}")
            else:
                 logger.info(f"🔍 TICKER RPC: {ticker_resp}")

            await asyncio.sleep(2.0)
            
    except Exception as e:
        logger.error(f"Error: {e}")
    finally:
        await client.close()
        await client.stream_manager.stop()
        logger.info("Closed.")

if __name__ == "__main__":
    asyncio.run(main())
