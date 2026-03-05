
import asyncio
import json
import logging
from pysdk.grvt_ccxt_ws import GrvtCcxtWS
from pysdk.grvt_ccxt_env import GrvtEnv, GrvtWSEndpointType

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

async def test_funding_tdg():
    env = GrvtEnv.PROD
    ws_client = GrvtCcxtWS(env=env, loop=asyncio.get_event_loop())
    
    logger.info("Connecting to TDG...")
    await ws_client.connect_channel(GrvtWSEndpointType.TRADE_DATA)
    
    try:
        logger.info("Subscribing to v1.funding on TDG...")
        msg = {
            "request_id": 999,
            "stream": "v1.funding",
            "feed": ["BTC_USDT_Perp"],
            "method": "subscribe",
            "is_full": True
        }
        await ws_client.ws[GrvtWSEndpointType.TRADE_DATA].send(json.dumps(msg))
        
        logger.info("Waiting for response...")
        response = await asyncio.wait_for(ws_client.ws[GrvtWSEndpointType.TRADE_DATA].recv(), timeout=10)
        logger.info(f"Response: {response}")
        
    except Exception as e:
        logger.error(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_funding_tdg())
