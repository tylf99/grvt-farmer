import sqlite3
import json
import os

def audit_db(path):
    print(f"\n--- AUDITING {path} ---")
    if not os.path.exists(path):
        print(f"File {path} does not exist.")
        return
    try:
        conn = sqlite3.connect(path)
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [t[0] for t in cur.fetchall()]
        print(f"Tables: {tables}")
        for t in tables:
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            count = cur.fetchone()[0]
            print(f"  Table {t}: {count} rows")
            
            cur.execute(f"SELECT * FROM {t} LIMIT 1")
            description = cur.description
            if not description: continue
            cols = [d[0] for d in description]
            
            # Check for Feb 6 or Feb 13
            cur.execute(f"SELECT * FROM {t}")
            all_rows = cur.fetchall()
            f6_count = 0
            match_103 = 0
            match_53 = 0
            for r in all_rows:
                r_str = str(r)
                if "2026-02-06" in r_str: f6_count += 1
                if "1.03" in r_str: match_103 += 1
                if "53." in r_str or "52.5" in r_str: match_53 += 1
            
            if f6_count: print(f"  - Found {f6_count} rows for Feb 6")
            if match_103: print(f"  - Found {match_103} rows matching '1.03'")
            if match_53: print(f"  - Found {match_53} rows matching '53.' or '52.5'")

    except Exception as e:
        print(f"Error auditing {path}: {e}")

if __name__ == "__main__":
    audit_db("grvt_farmer.db")
    audit_db("trades.db")
    audit_db("dnaf_trades.db")

    print("\n--- LOG AUDIT ---")
    os.system("grep -E '1\\.03|42\\.24|53\\.' /tmp/dnaf_debug.log | tail -n 20")
    os.system("grep -E '1\\.03|42\\.24|53\\.' /tmp/dnaf_terminal.log | tail -n 20")
