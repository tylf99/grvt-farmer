
import asyncio
import json
import logging
import websockets

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("PubStream")

async def main():
    ws_url = "wss://market-data.grvt.io/ws"
    logger.info(f"Connecting to {ws_url} (No Auth)...")
    
    async with websockets.connect(ws_url) as ws:
        logger.info("✅ Connected.")
        
        req_id = 123456
        payload = {
            "method": "subscribe",
            "params": {
                "channels": ["ticker.s.BTC_USDT_Perp"]
            },
            "id": req_id
        }
        
        logger.info(f"Sending: {json.dumps(payload)}")
        await ws.send(json.dumps(payload))
        
        for i in range(5):
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=3.0)
                logger.info(f"RECV: {msg}")
            except Exception as e:
                logger.warning(f"Wait error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
