#!/bin/bash
# Script to restart the DNAF bot and Manual Hedge Watchdog
cd /root/grvt-farmer

echo "🛑 Stopping existing processes..."
pkill -f cli_terminal.py
pkill -f manual_hedge_watchdog.py
sleep 2

echo "🚀 Starting Main Bot (cli_terminal)..."
tmux new-session -d -s dnaf "./venv/bin/python3 cli_terminal.py"

echo "🚀 Starting Manual Hedge Watchdog..."
nohup ./venv/bin/python manual_hedge_watchdog.py --env mainnet > /tmp/watchdog.log 2>&1 &

echo "✅ Bot and Watchdog restarted."
