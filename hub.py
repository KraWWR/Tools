#!/usr/bin/env python3
"""KraWWR Tools - okno z lista narzedzi (DALI Tool, Pomiar baterii, ...). Klik uruchamia narzedzie w osobnym oknie.

Slucha tylko na 127.0.0.1, wymaga losowego tokenu. Zamyka sie po zamknieciu okna.
"""
import argparse, json, os, secrets, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import appwin  # noqa: E402

TOKEN = secrets.token_urlsafe(24)
LAST_PING = [time.time()]
PY = sys.executable

TOOLS = [
    {"id": "dali", "name": "DALI Tool", "desc": "Monitor magistrali DALI i sterowanie, w tym oprawy awaryjne (Lunatone DALI USB).",
     "cmd": [PY, os.path.join(HERE, "tools", "dali", "launch.py")], "icon": "dali", "os": "linux"},
    {"id": "battery", "name": "Pomiar baterii", "desc": "Ładowanie i rozładowanie akumulatora: napięcie, prąd, pojemność, wykresy, eksport CSV.",
     "cmd": [PY, os.path.join(HERE, "tools", "battery", "launch.py")], "icon": "battery"},
    {"id": "tablet", "name": "Sterowanie tabletem", "desc": "Podgląd ekranu i zdalna obsługa tabletu Glamox (zrzuty z API + ADB), z instrukcją przygotowania tabletu.",
     "cmd": [PY, os.path.join(HERE, "tools", "tablet", "launch.py")], "icon": "tablet", "os": "linux"},
    {"id": "flash", "name": "Flashowanie", "desc": "Zapis obrazu systemu na płytkę VX3 / VX4 (CM) przez USB. Obraz wskazuje użytkownik.",
     "cmd": [PY, os.path.join(HERE, "tools", "flash", "launch.py")], "icon": "flash", "os": "linux"},
    {"id": "production", "name": "Procedura produkcyjna", "desc": "Uruchamianie procedury produkcyjnej VX3 / VX4 z pakietu wskazanego przez użytkownika.",
     "cmd": [PY, os.path.join(HERE, "tools", "production", "launch.py")], "icon": "prod", "os": "linux"},
]
BY_ID = {t["id"]: t for t in TOOLS}


def public():
    return [{k: v for k, v in t.items() if k != "cmd"} | {"ready": "cmd" in t} for t in TOOLS]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _ok_req(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if not self._ok_req(): return self._json(403, {"error": "host"})
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            html = open(os.path.join(HERE, "hub", "index.html"), "rb").read().replace(b"__TOKEN__", TOKEN.encode())
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html))); self.send_header("Cache-Control", "no-store")
            self.end_headers(); self.wfile.write(html)
        elif path == "/api/tools":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            LAST_PING[0] = time.time(); self._json(200, {"tools": public()})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._ok_req() or self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
        if self.path != "/api/launch": return self._json(404, {"error": "not found"})
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            t = BY_ID.get(d.get("id"))
            if not t or "cmd" not in t: return self._json(400, {"error": "nieznane lub niedostepne narzedzie"})
            subprocess.Popen(t["cmd"], cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self._json(200, {"ok": True})
        except Exception as ex:
            self._json(500, {"error": f"{type(ex).__name__}: {ex}"})


def watchdog(srv, timeout):
    while True:
        time.sleep(2)
        if time.time() - LAST_PING[0] > timeout:
            srv.shutdown(); return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8760)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    srv = None
    for p in range(a.port, a.port + 5):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), H); break
        except OSError: continue
    if not srv: sys.exit("Brak wolnego portu.")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print("KraWWR Tools:", url)
    if not a.no_browser:
        LAST_PING[0] = time.time() + 20
        threading.Timer(0.4, lambda: appwin.open_window(url, "hub", "1100,760", wm_class="glamox-tools")).start()
        threading.Thread(target=watchdog, args=(srv, 25), daemon=True).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
