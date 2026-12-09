#!/bin/sh
# Uruchamia Battery Tool (Linux/macOS). Wymaga python3 i pyserial.
cd "$(dirname "$0")"
python3 -c "import serial" 2>/dev/null || python3 -m pip install --user --no-index --find-links wheels pyserial || python3 -m pip install --user pyserial
exec python3 battery_server.py
