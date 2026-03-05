import asyncio
import os
from datetime import datetime, timezone

# Assuming we are in /root/grvt-farmer
import sys
sys.path.append("/root/grvt-farmer")

from dnaf.storage.db import TradeLogger

async def diagnostic():
    db = TradeLogger(db_path="dnaf_trades.db")
    trades = await db.get_all_open_trades()
    
    print(f"Total active/open trades in DB: {len(trades)}")
    now = datetime.now(timezone.utc)
    
    for t in trades:
        entry_time = datetime.strptime(t['timestamp'], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        age = now - entry_time
        print(f"Asset: {t['pair']}, Status: {t['status']}, Age: {age}, Timestamp: {t['timestamp']}")

if __name__ == "__main__":
    asyncio.run(diagnostic())
