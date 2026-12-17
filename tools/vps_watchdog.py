import os
import time
import subprocess
import httpx
from datetime import datetime

# Configuration
HEARTBEAT_FILE = "/tmp/dnaf_bot_heartbeat"
MAX_AGE_SECONDS = 120  # 2 minutes
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def send_telegram_alert(msg):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram alerts are not configured.")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        with httpx.Client() as client:
            client.post(url, json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": f"🚨 **DNAF WATCHDOG ALERT**\n\n{msg}",
                "parse_mode": "Markdown"
            }, timeout=10)
    except Exception as e:
        print(f"Failed to send TG alert: {type(e).__name__}")

def check_health():
    if not os.path.exists(HEARTBEAT_FILE):
        return False, "Heartbeat file missing."
    
    mtime = os.path.getmtime(HEARTBEAT_FILE)
    age = time.time() - mtime
    
    if age > MAX_AGE_SECONDS:
        return False, f"Heartbeat is STALE (Age: {int(age)}s)."
    
    return True, "Bot is healthy."

def restart_service():
    print(f"[{datetime.now()}] 🛠 Restarting dnaf-bot service...")
    try:
        subprocess.run(["systemctl", "restart", "dnaf-bot"], check=True)
        return True
    except Exception as e:
        print(f"Failed to restart service: {e}")
        return False

if __name__ == "__main__":
    print(f"[{datetime.now()}] 🛡 Watchdog active. Checking every 60s...")
    while True:
        is_healthy, reason = check_health()
        if not is_healthy:
            print(f"[{datetime.now()}] 🚨 HEALTH CHECK FAILED: {reason}")
            send_telegram_alert(f"Bot unresponsive: {reason}\nAttempting auto-restart...")
            
            if restart_service():
                send_telegram_alert("✅ Bot service restarted successfully.")
            else:
                send_telegram_alert("❌ FAILED to restart bot service. Manual intervention required!")
        
        time.sleep(60)
