import pytest
import aiosqlite
import os
from dnaf.storage.db import TradeLogger

@pytest.mark.asyncio
async def test_db_persistence():
    test_db = "tests/test_trades.db"
    if os.path.exists(test_db):
        os.remove(test_db)
        
    logger = TradeLogger(db_path=test_db)
    await logger.init_db()
    
    # Log a trade
    await logger.log_trade(
        pair="ETH/BTC",
        grvt_id="g123",
        ext_id="e456",
        side="BUY",
        size=0.1,
        p_grvt=2500.0,
        p_ext=2505.0,
        delta=0.0,
        status="SUCCESS"
    )
    
    # Retrieve trades
    trades = await logger.get_trades(limit=5)
    assert len(trades) == 1
    assert trades[0]['pair'] == "ETH/BTC"
    assert trades[0]['price_grvt'] == 2500.0
    
    if os.path.exists(test_db):
        os.remove(test_db)
