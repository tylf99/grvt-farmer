
import asyncio
import logging
import os
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.core.execution import ExecutionManager
from dnaf.storage.db import TradeLogger

# Configure logging to console
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("LiveWSTest")

async def test_live_fill():
    print("🚀 Starting Live Fill Test on Testnet...")
    
    # Init auth
    g_auth = GRVTAuth(env="testnet")
    e_auth = ExtendedAuth(env="testnet")
    await g_auth.login()
    
    # Init clients
    grvt = GRVTClient(g_auth)
    ext = ExtendedClient(e_auth)
    db = TradeLogger("test_trades.db")
    telegram = MagicMock() # We don't need real telegram for log check
    telegram.send_message = AsyncMock()
    
    executor = ExecutionManager(grvt, ext, db, telegram)
    
    # Custom log callback to see output
    def _tui_log(msg):
        print(f"DEBUG_LOG: {msg}")
    executor.set_logger(_tui_log)
    
    print("📈 Executing a small trade on ETH...")
    # ETH is liquid on testnet
    try:
        # 0.01 ETH is small enough
        # We'll use execute_atomic_trade
        task = asyncio.create_task(executor.execute_atomic_trade("ETH", 50, "LONG_GRVT_SHORT_EXT"))
        
        # Wait for up to 60s for fill
        start_time = asyncio.get_event_loop().time()
        found_fill = False
        while asyncio.get_event_loop().time() - start_time < 60:
            await asyncio.sleep(1)
            # We check if the logs show the fill notify
            # In a real test we'd capture the output, but for now we'll just wait and see
            
        print("Test timed out or finished.")
        task.cancel()
    except Exception as e:
        print(f"❌ Test failed: {e}")

from unittest.mock import MagicMock, AsyncMock
if __name__ == "__main__":
    asyncio.run(test_live_fill())
