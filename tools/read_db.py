import sqlite3
import os

def read_db():
    db_path = "/root/grvt-farmer/dnaf_trades.db"
    if not os.path.exists(db_path):
        print(f"File not found: {db_path}")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 1. Get Tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    print(f"Tables: {tables}")
    
    # 2. Check audits if exists
    for (table_name,) in tables:
        if "audit" in table_name.lower() or "recon" in table_name.lower():
            print(f"\n--- Content of {table_name} (First 10) ---")
            try:
                cursor.execute(f"SELECT * FROM {table_name} ORDER BY timestamp ASC LIMIT 10")
                rows = cursor.fetchall()
                for r in rows:
                    print(r)
            except Exception as e:
                print(f"Error reading {table_name}: {e}")
                
    conn.close()

if __name__ == "__main__":
    read_db()
