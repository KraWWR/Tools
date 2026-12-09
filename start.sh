#!/bin/sh
# Uruchamia Battery Tool jako okno aplikacji (Linux/macOS). Wymaga python3; pyserial instaluje sie sam do ~/.battery-tool/venv.
cd "$(dirname "$0")"
V="$HOME/.battery-tool/venv"
if ! "$V/bin/python" -c "import serial" 2>/dev/null; then
  python3 -m venv "$V" && "$V/bin/pip" install -q --no-index --find-links wheels pyserial || "$V/bin/pip" install -q pyserial || exit 1
fi
exec "$V/bin/python" battery_server.py
