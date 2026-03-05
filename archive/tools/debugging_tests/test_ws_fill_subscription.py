
import asyncio
import logging
from unittest.mock import MagicMock, AsyncMock
from dnaf.core.execution import ExecutionManager
from pysdk.grvt_ccxt_env import GrvtWSEndpointType

async def test_ws_subscription_logic():
    print("🔍 Testing WebSocket subscription logic...")
    
    # Mock dependencies
    grvt = MagicMock()
    grvt.stream_manager = MagicMock()
    grvt.stream_manager.ws_client = MagicMock()
    grvt.stream_manager.start_private = AsyncMock()
    grvt.stream_manager.ws_client.subscribe = AsyncMock()
    
    grvt.get_ticker = AsyncMock(return_value={'last_price': 2500.0})
    grvt.get_instrument_precision = AsyncMock(return_value=0.01)
    grvt.get_instrument_tick_size = AsyncMock(return_value=0.1)
    grvt.place_limit_order = AsyncMock(return_value={'order_id': '123', 'client_order_id': 'abc'})
    
    ext = MagicMock()
    ext.get_instrument_precision = AsyncMock(return_value=0.01)
    
    db = MagicMock()
    db.log_trade = AsyncMock()
    
    telegram = MagicMock()
    telegram.send_message = AsyncMock()
    
    executor = ExecutionManager(grvt, ext, db, telegram)
    
    # We want to test if it reaches the subscribe call without AttributeError
    # We'll wrap the actual execution in a try-except to catch the specific error we fixed
    try:
        # We'll use a timeout because the loop in execute_atomic_trade is infinite
        task = asyncio.create_task(executor.execute_atomic_trade("ETH", 100, "LONG_GRVT_SHORT_EXT"))
        
        # Wait a bit for it to hit the subscription logic
        await asyncio.sleep(1)
        
        # Verify calls
        grvt.stream_manager.start_private.assert_called_once()
        grvt.stream_manager.ws_client.subscribe.assert_called_once()
        
        # Check args of subscribe
        args, kwargs = grvt.stream_manager.ws_client.subscribe.call_args
        assert args[0] == "fill"
        assert kwargs['ws_end_point_type'] == GrvtWSEndpointType.TRADE_DATA
        
        print("✅ WebSocket subscription logic verified correctly!")
        task.cancel()
    except AssertionError as e:
        print(f"❌ Verification failed: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_ws_subscription_logic())
