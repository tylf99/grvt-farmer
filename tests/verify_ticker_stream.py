
import asyncio
import logging
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

async def main():
    logger.info("Initializing...")
    try:
        # Auth
        auth = GRVTAuth()
        client = GRVTClient(auth) # Initializes Stream Manager
        
        # Trigger implicit auth
        await client.get_account_summary()
        logger.info("Authenticated.")
        
        instrument = "BTC_USDT_Perp"
        logger.info(f"Starting Ticker Stream for {instrument}...")
        
        # Start Stream
        await client.stream_manager.start([instrument])
        
        logger.info("Waiting for data via Ticker Stream...")
        for i in range(15):
            await asyncio.sleep(2)
            
            # Check Cache
            data = client.stream_manager.get_funding_rate(instrument)
            if data:
                r = data['rate']
                i_val = data['interval'] # 'i' is iterator
                apy = r * (24/i_val) * 365
                logger.info(f"✅ CACHE HIT: Rate={r} Interval={i_val}h APY={apy:.2f}%")
                if r == 0.0001:
                    logger.info("🎯 MATCHES PREDICTED RATE (0.01%)!")
            else:
                logger.info("⏳ Waiting for cache...")
                
    except Exception as e:
        logger.error(f"Error: {e}")
    finally:
        await client.close()
        await client.stream_manager.stop()
        logger.info("Done.")

if __name__ == "__main__":
    asyncio.run(main())
