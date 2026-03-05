import json
from datetime import datetime, timezone

def get_week_label(dt):
    windows = [
        ("Jan 14 - Jan 20", datetime(2026, 1, 14, tzinfo=timezone.utc), datetime(2026, 1, 20, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 21 - Jan 27", datetime(2026, 1, 21, tzinfo=timezone.utc), datetime(2026, 1, 27, 23, 59, 59, tzinfo=timezone.utc)),
        ("Jan 28 - Feb 03", datetime(2026, 1, 28, tzinfo=timezone.utc), datetime(2026, 2, 3, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 04 - Feb 10", datetime(2026, 2, 4, tzinfo=timezone.utc), datetime(2026, 2, 10, 23, 59, 59, tzinfo=timezone.utc)),
        ("Feb 11 - Feb 17", datetime(2026, 2, 11, tzinfo=timezone.utc), datetime(2026, 2, 17, 23, 59, 59, tzinfo=timezone.utc)),
    ]
    for label, start, end in windows:
        if start <= dt <= end:
            return label
    return "Other"

def debug_grouping():
    with open("pnl_data_atomic.json", "r") as f:
        data = json.load(f)

    print("--- GRVT DEBUG ---")
    for item in data["grvt_items"]:
        dt = datetime.fromtimestamp(item["timestamp"] / 1000, tz=timezone.utc)
        w = get_week_label(dt)
        if "LINEA" in str(item):
            print(f"  {dt} | {w} | Vol: {item['volume']}")

if __name__ == "__main__":
    debug_grouping()
