import asyncio
import os
import sqlite3
from datetime import datetime, timezone

async def locate_db():
    db_files = [f for f in os.listdir("/root/grvt-farmer") if f.endswith(".db")]
    print(f"Found DB files: {db_files}")
    
    for db_f in db_files:
        db_path = f"/root/grvt-farmer/{db_f}"
        print(f"\nScanning: {db_path}...")
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trades';")
            table = cursor.fetchone()
            if table:
                print(f"✅ Found 'trades' table in {db_f}")
                cursor.execute("SELECT pair, timestamp, status FROM trades WHERE status != 'PRECLAIM_LOCK' ORDER BY timestamp DESC LIMIT 5;")
                rows = cursor.fetchall()
                for r in rows:
                    print(f"  - {r}")
            else:
                print(f"❌ No 'trades' table in {db_f}")
            conn.close()
        except Exception as e:
            print(f"⚠️ Error reading {db_f}: {e}")

if __name__ == "__main__":
    asyncio.run(locate_db())
