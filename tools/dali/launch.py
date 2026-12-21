#!/usr/bin/env python3
"""Uruchamia DALI Tool: lokalny serwer (jesli nie dziala) + okno aplikacji. Serwer konczy sie sam ~90 s po zamknieciu okna."""
import os, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import appwin  # noqa: E402

PORT = 8791
URL = f"http://127.0.0.1:{PORT}/"


def health():
    try:
        urllib.request.urlopen(URL + "api/health", timeout=1).read(); return True
    except Exception:
        return False


def main():
    if not health():
        logdir = os.path.join(appwin.DATA, "dali"); os.makedirs(logdir, exist_ok=True)
        log = open(os.path.join(logdir, "server.log"), "ab")
        args = [sys.executable, os.path.join(HERE, "dali_server.py"), "--port", str(PORT), "--idle-exit", "90"]
        if "--sim" in sys.argv:
            args.append("--sim")
        subprocess.Popen(args, cwd=HERE, stdout=log, stderr=log, start_new_session=True)
        for _ in range(40):
            if health(): break
            time.sleep(0.15)
    if not health():
        appwin.notify("DALI Tool", "Nie udalo sie uruchomic serwera (sprawdz ~/.glamox-tools/dali/server.log, interfejs Lunatone DALI USB i regule udev: tools/dali/99-lunatone-dali.rules).")
        return 1
    appwin.open_window(URL, "dali", "1440,900", wm_class="dali-tool", icon=os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.svg"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
