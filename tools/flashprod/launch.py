#!/usr/bin/env python3
"""Uruchamia Flash / Produkcja (lokalny serwer + okno aplikacji)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE); sys.path.insert(0, HERE)
import flashprod_server  # noqa: E402
flashprod_server.main()
