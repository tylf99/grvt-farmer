import asyncio
import os
import aiosqlite
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, AsyncMock

from dnaf.storage.db import TradeLogger
from dnaf.monitor.risk import RiskConsolidator

async def run_logic_once(risk):
    # Extracted logic from age_monitor_loop for testing
    now = datetime.now(timezone.utc)
    open_trades = await risk.db.get_all_open_trades()
    active_positions = await risk.shadow.get_all_positions()
    active_assets = {p['asset'] for p in active_positions}
    
    for trade in open_trades:
        asset = trade['pair']
        if asset not in active_assets: continue
        
        # PERSISTENT CHECK
        if asset in risk.notified_24h or trade.get('notified_24h'): continue
        
        entry_time = datetime.strptime(trade['timestamp'], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        age = now - entry_time
        if age.total_seconds() >= 86400:
            await risk.telegram.send_message(f"Alert for {asset}")
            risk.notified_24h.add(asset)
            await risk.db.mark_24h_notified(asset)

async def test_main():
    db_path = "/tmp/test_persistence.db"
    if os.path.exists(db_path): os.remove(db_path)
    
    db = TradeLogger(db_path=db_path)
    await db.init_db()
    
    # 1. Past trade
    past_time = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    async with aiosqlite.connect(db_path) as conn:
        await conn.execute(
            "INSERT INTO trades (pair, grvt_order_id, ext_order_id, side, size, timestamp, status) VALUES (?,?,?,?,?,?,?)",
            ("TEST", "G1", "E1", "BUY", 1.0, past_time, "OPEN")
        )
        await conn.commit()
    
    # Mocks
    grvt = MagicMock()
    ext = MagicMock()
    tg = MagicMock()
    tg.send_message = AsyncMock()
    
    risk = RiskConsolidator(grvt, ext, db, tg)
    # Inject mock shadow
    risk.shadow = MagicMock()
    risk.shadow.get_all_positions = AsyncMock(return_value=[{"asset": "TEST", "size": 1.0}])
    
    # FIRST RUN
    await run_logic_once(risk)
    assert tg.send_message.call_count == 1
    print("✅ Alert sent on first run")
    
    # Check DB state
    t2 = await db.get_all_open_trades()
    assert t2[0]['notified_24h'] == 1
    print("✅ Persistent notified_24h is 1 in DB")
    
    # SECOND RUN (New instance, Reset memory but keep DB)
    risk2 = RiskConsolidator(grvt, ext, db, tg)
    risk2.shadow = MagicMock()
    risk2.shadow.get_all_positions = AsyncMock(return_value=[{"asset": "TEST", "size": 1.0}])
    
    await run_logic_once(risk2)
    assert tg.send_message.call_count == 1 # Still 1 from before
    print("✅ No alert sent on second run (persisted in DB)")

if __name__ == "__main__":
    asyncio.run(test_main())
