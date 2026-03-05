import sqlite3
import os

db_path = '/root/grvt-farmer/dnaf_trades.db'
if not os.path.exists(db_path):
    db_path = 'dnaf_trades.db'

if not os.path.exists(db_path):
    print(f"DB not found.")
else:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM trades WHERE pair LIKE '%LINEA%' ORDER BY timestamp DESC")
    rows = cursor.fetchall()
    for row in rows:
        print(dict(row))
    conn.close()
