import sqlite3
import os

db_path = "/root/grvt-farmer/dnaf_trades.db"
conn = sqlite3.connect(db_path)
cursor = conn.cursor()
cursor.execute("SELECT pair, timestamp, notified_24h FROM trades WHERE status != 'PRECLAIM_LOCK' ORDER BY timestamp DESC LIMIT 5;")
rows = cursor.fetchall()
for r in rows:
    print(r)
conn.close()
