
import asyncio
import json
import logging
import websockets
from pysdk.grvt_ccxt_env import GrvtEnv, GrvtWSEndpointType, get_grvt_ws_endpoint

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

async def test_guesses():
    # Only testing Market Data as funding is market data
    # TDG requires auth and is unlikely for public funding data
    
    url = get_grvt_ws_endpoint(GrvtEnv.PROD.value, GrvtWSEndpointType.MARKET_DATA)
    logger.info(f"Connecting to {url}")
    
    async with websockets.connect(url) as ws:
        guesses = [
            "funding",
            "funding.s",
            "funding_rate",
            "funding_rate.s",
            "v1.funding", 
            "v1.funding_rate",
            "perpetual.funding",
            "instrument.funding",
            "market.funding",
        ]
        
        for stream in guesses:
            logger.info(f"--- Testing {stream} ---")
            # Construct legacy subscribe message
            # Note: The server expects "stream" to be the raw name (e.g. "ticker.s")
            # If we send "funding", the SDK might prepend v1, but here we send raw.
            # We try both with and without v1 prefix manually if needed, but the server usually expects "v1.stream".
            
            # Let's try sending exact strings first, assuming the server wants "v1.something"
            
            candidates = [stream, f"v1.{stream}"]
            
            for s in candidates:
                msg = {
                    "request_id": 999,
                    "stream": s,
                    "feed": ["BTC_USDT_Perp"],
                    "method": "subscribe",
                    "is_full": True
                }
                logger.info(f"Sending: {json.dumps(msg)}")
                await ws.send(json.dumps(msg))
                
                try:
                    response = await asyncio.wait_for(ws.recv(), timeout=2)
                    logger.info(f"Response: {response}")
                except asyncio.TimeoutError:
                    logger.info("Timeout")
                except Exception as e:
                    logger.error(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_guesses())
