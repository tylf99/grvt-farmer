#!/bin/bash
cd /root/grvt-farmer
export PYTHONPATH=$PYTHONPATH:.
pkill -f cli_terminal.py
sleep 1
./venv/bin/python3 cli_terminal.py > bot_output_persist.log 2>&1
