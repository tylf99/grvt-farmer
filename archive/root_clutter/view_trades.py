
import sqlite3
from datetime import datetime
from dnaf.config import settings

def view_trades():
    db_path = settings.DB_PATH
    conn = sqlite3.connect(db_path)
    # Get column names
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(trades)")
    cols = [c[1] for c in cursor.fetchall()]
    
    # Query trades
    cursor.execute("SELECT * FROM trades ORDER BY timestamp DESC LIMIT 20")
    rows = cursor.fetchall()
    
    if not rows:
        print("\n📭 No trades recorded in dnaf_trades.db yet.")
        return

    print(f"\nLast 20 Hedge Operations (Mainnet):")
    print("-" * 120)
    print(f"{'Time (UTC)':<20} | {'Pair':<10} | {'Side':<6} | {'Size':<8} | {'GRVT P':<10} | {'Ext P':<10} | {'Diff':<8} | {'Status'}")
    print("-" * 120)
    
    for r in rows:
        # Based on table: id, timestamp, pair, grvt_id, ext_id, side, size, p_grvt, p_ext, delta, status
        # Note: sqlite3 output might vary depending on schema version, using index-based for safety
        ts = r[1]
        pair = r[2]
        side = r[5]
        size = r[6]
        p_g = r[7]
        p_e = r[8]
        status = r[10]
        
        # Calculate slippage/diff
        diff = "N/A"
        try:
             if p_g and p_e:
                 diff = f"{abs(float(p_g) - float(p_e)):.2f}"
        except:
             pass

        print(f"{ts:<20} | {pair:<10} | {side:<6} | {size:<8} | {p_g:<10} | {p_e:<10} | {diff:<8} | {status}")
    
    conn.close()

if __name__ == "__main__":
    view_trades()
