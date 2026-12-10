#!/usr/bin/env python3
"""Uruchamia Flashowanie (lokalny serwer + okno aplikacji)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE); sys.path.insert(0, HERE)
import flash_server  # noqa: E402
flash_server.main()
