#!/bin/bash
# DNAF Bot Self-Healing Watchdog
# This script monitors the /tmp/dnaf_heartbeat file updated by the Python bot.
# If the file hasn't been touched for > X seconds, it restarts the bot.

HEARTBEAT_FILE='/tmp/dnaf_heartbeat'
THRESHOLD=150
TG_TOKEN="${TELEGRAM_BOT_TOKEN:-${TELEGRAM_TOKEN:-}}"
CHAT_ID="${TELEGRAM_CHAT_ID:-}"
TG_URL="https://api.telegram.org/bot$TG_TOKEN/sendMessage"

echo "[$(date)] Starting DNAF Self-Healing Watchdog..."

while true; do
    if [ ! -f $HEARTBEAT_FILE ]; then
        # If file missing, bot probably just started or crashed early
        sleep 60
        continue
    fi

    LAST_TOUCH=$(stat -c %Y $HEARTBEAT_FILE)
    NOW=$(date +%s)
    DIFF=$((NOW - LAST_TOUCH))

    if [ $DIFF -gt $THRESHOLD ]; then
        echo "[$(date)] ALERT: Bot heartbeat is $DIFF seconds old. Stalled thread detected."
        
        # Notify user
        curl -s -X POST $TG_URL \
            -d "chat_id=$CHAT_ID" \
            -d "text=🛠 DNAF BOT RECOVERY: Stalled loop detected (${DIFF}s lag). Attempting auto-restart..." \
            -d "parse_mode=Markdown"

        # Force restart
        systemctl restart dnaf-bot.service
        
        # Reset heartbeat to give it time to start
        touch $HEARTBEAT_FILE
        sleep 60
    fi

    sleep 30
done
