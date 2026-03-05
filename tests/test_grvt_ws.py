
import asyncio
import logging
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

async def test_integrated_polling():
    """
    Verifies that GRVTClient correctly initializes the Stream Manager,
    authenticates it, and receives funding data via RPC polling.
    """
    logger.info("Initializing GRVT Client (End-to-End)...")
    try:
        auth = GRVTAuth()
        client = GRVTClient(auth)
        
        # We must initialize raw_client to get auth
        # client._ensure_instruments called lazily or manually?
        # Let's force some calls to trigger auth
        logger.info("Triggering Auth via get_account_summary...")
        await client.get_account_summary()
        
        # Give a moment for _ensure_stream_auth task to complete
        await asyncio.sleep(2)
        
        # Start Stream manually or via init simulation
        instruments = ["BTC_USDT_Perp", "ETH_USDT_Perp", "SOL_USDT_Perp"]
        logger.info(f"Starting Stream for {instruments}")
        await client.stream_manager.start(instruments)
        
        logger.info("Waiting 10 seconds for data (allowing for auth/polling)...")
        await asyncio.sleep(10)
        
        # Check cache via client
        logger.info("-" * 40)
        logger.info("CLIENT CACHE INSPECTION:")
        has_data = False
        for inst in instruments:
            # use get_funding_rate which uses cache safely
            rate = await client.get_funding_rate(inst)
            cached_raw = client.stream_manager.funding_cache.get(inst)
            
            if rate is not None:
                has_data = True
                logger.info(f"✅ {inst}: {rate:.10f} (Raw Cache: {cached_raw})")
            else:
                logger.warning(f"❌ {inst}: None (Raw Cache: {cached_raw})")
        logger.info("-" * 40)
        
        if has_data:
            logger.info("TEST PASSED: Funding data received via Authenticated RPC polling.")
        else:
            logger.error("TEST FAILED: No funding data. Check Auth logs.")

        # Cleanup
        await client.close()
        await client.stream_manager.stop()
            
    except Exception as e:
        logger.error(f"TEST ERROR: {e}")

if __name__ == "__main__":
    asyncio.run(test_integrated_polling())
