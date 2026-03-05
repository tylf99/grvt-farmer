
import asyncio
import logging
import os
import json
import time

from dnaf.connectors.grvt_client import GRVTClient
# from dnaf.config import CONTRACT_CONFIG # Unused
# from dnaf.utils import setup_logger # Unused
import pysdk.grvt_raw_types as types

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

async def run():
    # Load Credentials
    # creds_file = "credentials.json"
    # if not os.path.exists(creds_file):
    #     logger.error(f"❌ {creds_file} not found! Run setup_credentials.py first.")
    #     return

    # Load Credentials - handled by GRVTAuth implicitly
    # with open(creds_file, "r") as f:
    #     creds = json.load(f)
    try:
        from dnaf.auth.grvt import GRVTAuth
        auth = GRVTAuth()
        client = GRVTClient(auth)
        
        logger.info("🔐 Authenticating (Implicit)...")
        # Trigger auth via account summary
        await client.get_account_summary()
        
        logger.info(f"✅ Authenticated")

        # Ensure we don't hit rate limits immediately
        logger.info("⏳ Waiting 15s to clear rate limits...")
        await asyncio.sleep(15)
        
        instruments = ["BTC_USDT_Perp", "ZK_USDT_Perp"]
        
        for inst in instruments:
            logger.info(f"🔍 Inspecting {inst} Ticker...")
            try:
                # Use raw client to call ticker_v1
                # Note: client.raw_client is initialized in login/init
                resp = await client.raw_client.ticker_v1(types.ApiTickerRequest(instrument=inst))
                
                # Handle response
                if hasattr(resp, 'result'):
                    res = resp.result
                    # It might be a Ticker object or list? SDK says ApiTickerResponse result is Ticker (not list)
                    # Let's inspect
                    if isinstance(res, list):
                        ticker = res[0]
                    else:
                        ticker = res
                        
                    # Dump keys
                    logger.info(f"--- {inst} ---")
                    # Check for rate fields (handling object attributes)
                    # SDK objects usually have attributes matching the dataclass
                    f_curr = getattr(ticker, 'funding_rate_8h_curr', 'MISSING')
                    f_avg = getattr(ticker, 'funding_rate_8h_avg', 'MISSING')
                    mark = getattr(ticker, 'mark_price', 'MISSING')
                    
                    logger.info(f"Funding 8h Curr: {f_curr}")
                    logger.info(f"Funding 8h Avg : {f_avg}")
                    logger.info(f"Mark Price     : {mark}")
                    logger.info(f"Full Dump      : {ticker}")
                    
                else:
                    logger.info(f"❌ Unexpected response format: {resp}")
                    
            except Exception as e:
                logger.error(f"❌ Failed to fetch ticker for {inst}: {e}")
            
            await asyncio.sleep(2)

    except Exception as e:
        logger.error(f"❌ Crash: {e}")
    finally:
        await client.close()

if __name__ == "__main__":
    asyncio.run(run())
