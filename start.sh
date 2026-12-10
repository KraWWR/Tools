#!/bin/sh
# KraWWR Tools (Linux): start.sh [hub|dali|battery|flash|production|tablet]   – domyślnie okno z listą narzędzi
cd "$(dirname "$(readlink -f "$0")")" || exit 1
V="$HOME/.glamox-tools/venv"
if ! "$V/bin/python" -c "import serial" 2>/dev/null; then
  python3 -m venv "$V" && "$V/bin/pip" install -q --no-index --find-links wheels pyserial || "$V/bin/pip" install -q pyserial || exit 1
fi
case "${1:-hub}" in
  dali)    exec "$V/bin/python" tools/dali/launch.py ;;
  battery) exec "$V/bin/python" tools/battery/launch.py ;;
  flash)   exec "$V/bin/python" tools/flash/launch.py ;;
  production) exec "$V/bin/python" tools/production/launch.py ;;
  tablet)  exec "$V/bin/python" tools/tablet/launch.py ;;
  *)       exec "$V/bin/python" hub.py ;;
esac
