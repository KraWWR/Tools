#!/usr/bin/env python3
"""Uruchamia Pomiar baterii (lokalny serwer + okno aplikacji). Wymaga pyserial."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE); sys.path.insert(0, HERE)
sys.argv = [sys.argv[0]] + sys.argv[1:]
import battery_server  # noqa: E402
battery_server.main()
