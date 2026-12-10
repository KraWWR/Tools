#!/usr/bin/env python3
"""Uruchamia Procedura produkcyjna (lokalny serwer + okno aplikacji)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE); sys.path.insert(0, HERE)
import production_server  # noqa: E402
production_server.main()
