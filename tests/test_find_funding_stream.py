import asyncio
import logging
import json
import os
from pysdk.grvt_ccxt_ws import GrvtCcxtWS
from pysdk.grvt_ccxt_env import GrvtEnv, GrvtWSEndpointType

# Configure Logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def test_stream(stream_name, gateway, selector):
    loop = asyncio.get_running_loop()
    ws = GrvtCcxtWS(env=GrvtEnv.PROD, loop=loop, logger=logger)
    
    print(f"\n--- Testing Stream: {stream_name} on Gateway: {gateway} with Selector: {selector} ---")
    
    received_message = asyncio.Event()

    async def callback(msg):
        print(f"!!! RECEIVED MESSAGE on {stream_name}: {json.dumps(msg, indent=2)}")
        received_message.set()

    try:
        # Manually register the callback and endpoint for testing
        versioned_stream = ws.get_versioned_stream(stream_name)
        if versioned_stream not in ws.callbacks[gateway]:
            ws.callbacks[gateway][versioned_stream] = {}
        ws.callbacks[gateway][versioned_stream][selector] = callback
        
        # Manually trigger subscription
        # We need to wait for connection first
        await ws.connect_channel(gateway)
        if ws.is_connection_open(gateway):
            # Formulate the subscription message manually to avoid SDK mapping limitations
            request_id = 999
            if gateway in [GrvtWSEndpointType.MARKET_DATA, GrvtWSEndpointType.TRADE_DATA]:
                sub_msg = json.dumps({
                    "request_id": request_id,
                    "stream": versioned_stream,
                    "feed": [selector],
                    "method": "subscribe",
                    "is_full": True
                })
            else:
                sub_msg = json.dumps({
                    "jsonrpc": "2.0",
                    "method": "subscribe",
                    "params": {
                        "stream": versioned_stream,
                        "selectors": [selector]
                    },
                    "id": request_id
                })
            
            print(f"Sending sub msg: {sub_msg}")
            await ws._send(gateway, sub_msg)
            
            # Wait for message
            try:
                await asyncio.wait_for(received_message.wait(), timeout=10)
                print(f"SUCCESS: Received data for {stream_name}")
                return True
            except asyncio.TimeoutError:
                print(f"TIMEOUT: No data received for {stream_name}")
                return False
        else:
            print(f"ERROR: Connection failed to {gateway}")
            return False
            
    except Exception as e:
        print(f"EXCEPTION: {e}")
        return False
    finally:
        await ws._close_connection(gateway)

async def main():
    # Test candidates
    candidates = [
        # (stream_name, gateway, selector)
        ("funding", GrvtWSEndpointType.MARKET_DATA, "BTC_USDT_Perp"),
        ("funding", GrvtWSEndpointType.MARKET_DATA_RPC_FULL, "BTC_USDT_Perp"),
        ("funding.s", GrvtWSEndpointType.MARKET_DATA, "BTC_USDT_Perp"),
        ("funding.d", GrvtWSEndpointType.MARKET_DATA, "BTC_USDT_Perp"),
        ("v1.funding", GrvtWSEndpointType.MARKET_DATA, "BTC_USDT_Perp"), # double versioning test
    ]
    
    for stream, gateway, selector in candidates:
        if await test_stream(stream, gateway, selector):
            print(f"\nFOUND WORKING CONFIG: {stream} @ {gateway}")
            break

if __name__ == "__main__":
    asyncio.run(main())
