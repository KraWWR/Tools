#!/usr/bin/env python3
"""Uruchamia Druk 3D (lokalny serwer + okno aplikacji)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE); sys.path.insert(0, HERE)
import print3d_server  # noqa: E402
print3d_server.main()
