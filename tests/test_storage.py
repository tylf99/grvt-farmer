import pytest
import os
import aiosqlite
from dnaf.storage.db import TradeLogger

@pytest.mark.asyncio
async def test_log_trade():
    test_db = "test_trades.db"
    if os.path.exists(test_db):
        os.remove(test_db)
        
    logger = TradeLogger(db_path=test_db)
    await logger.init_db()
    
    await logger.log_trade("BTC/USDT", "g1", "e1", "LONG", 0.1, 50000, 50005, 0.0, "FILLED")
    
    async with aiosqlite.connect(test_db) as db:
        async with db.execute("SELECT pair, status FROM trades") as cursor:
            row = await cursor.fetchone()
            assert row[0] == "BTC/USDT"
            assert row[1] == "FILLED"
            
    os.remove(test_db)
