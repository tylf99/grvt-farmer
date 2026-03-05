
import asyncio
import json
import logging
import os
import time
import websockets
from dnaf.auth.grvt import GRVTAuth
from pysdk.grvt_raw_async import GrvtRawAsync
from pysdk.grvt_raw_env import GrvtEnv

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger("SimpleStream")

async def main():
    logger.info("1. Authenticating to get Session Token...")
    auth = GRVTAuth()
    env = GrvtEnv.PROD
    
    from pysdk.grvt_raw_base import GrvtApiConfig

    # helper to get cookie
    config = GrvtApiConfig(
        env=env,
        api_key=auth.api_key,
        private_key=auth.private_key,
        trading_account_id=auth.account_id,
        logger=logger,
    )
    
    import pysdk.grvt_raw_types as types
    raw_client = GrvtRawAsync(config)
    try:
        # call to populate cookies
        await raw_client.sub_account_summary_v1(types.ApiSubAccountSummaryRequest(sub_account_id=0))
        
        cookie_jar = raw_client._session.cookie_jar
        gravity_token = None
        account_id_header = auth.account_id
        
        for cookie in cookie_jar:
            if cookie.key == "gravity":
                gravity_token = cookie.value
                break
        
        if not gravity_token:
            logger.error("❌ Failed to get gravity token")
            return

        logger.info(f"✅ Auth Success. Token found.")
    finally:
        await raw_client._session.close()

    # 2. Connect to WebSocket
    ws_url = "wss://market-data.grvt.io/ws/full"
    logger.info(f"2. Connecting to {ws_url}...")
    
    headers = {
        "Cookie": f"gravity={gravity_token}",
        "X-Grvt-Account-Id": account_id_header
    }
    
    async with websockets.connect(ws_url, extra_headers=headers) as ws:
        logger.info("✅ Connected.")
        
        # 3. Poll Loop
        instrument = "BTC_USDT_Perp"
        logger.info(f"3. Polling {instrument}...")
        
        # Try standard SUBSCRIBE to verify JSON-RPC structure
        req_id = int(time.time() * 1000)
        payload = {
            "jsonrpc": "2.0",
            "method": "subscribe",
            "params": {
                "channels": ["ticker.s.BTC_USDT_Perp"]
            },
            "id": req_id
        }
        
        await ws.send(json.dumps(payload))
        logger.info(f"Sent SUBSCRIBE ID:{req_id}")
        
        for i in range(5):
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=2.0)
                data = json.loads(msg)
                logger.info(f"RECV: {data}")
            except Exception as e:
                logger.warning(f"Error: {e}")
            
            await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(main())
