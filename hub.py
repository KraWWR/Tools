#!/usr/bin/env python3
"""KraWWR Tools - okno z lista narzedzi (DALI Tool, Pomiar baterii, ...). Klik uruchamia narzedzie w osobnym oknie.

Slucha tylko na 127.0.0.1, wymaga losowego tokenu. Zamyka sie po zamknieciu okna.
"""
import argparse, hashlib, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import appwin  # noqa: E402
import srvbase  # noqa: E402
from updater import update_check, update_apply, update_status, api_status, local_version, UPD, TOOL_IDS  # noqa: E402,F401

TOKEN = secrets.token_urlsafe(24)
LAST_PING = [time.time()]
PY = sys.executable

TOOLS = [
    {"id": "dali", "name_en": 'DALI Tool', "desc_en": 'DALI bus monitor and control, including emergency luminaires (Lunatone DALI USB).', "name": "DALI Tool", "desc": "Monitor magistrali DALI i sterowanie, w tym oprawy awaryjne (Lunatone DALI USB).",
     "cmd": [PY, os.path.join(HERE, "tools", "dali", "launch.py")], "icon": "dali", "os": "linux"},
    {"id": "battery", "name_en": 'Battery measurement', "desc_en": 'Battery charge and discharge: voltage, current, capacity, charts, CSV export.', "name": "Pomiar baterii", "desc": "Ładowanie i rozładowanie akumulatora: napięcie, prąd, pojemność, wykresy, eksport CSV.",
     "cmd": [PY, os.path.join(HERE, "tools", "battery", "launch.py")], "icon": "battery"},
    {"id": "tablet", "name_en": 'Tablet control', "desc_en": 'Screen preview and remote control of a Glamox tablet (API screenshots + ADB), with tablet setup instructions.', "name": "Sterowanie tabletem", "desc": "Podgląd ekranu i zdalna obsługa tabletu Glamox (zrzuty z API + ADB), z instrukcją przygotowania tabletu.",
     "cmd": [PY, os.path.join(HERE, "tools", "tablet", "launch.py")], "icon": "tablet", "os": "linux"},
    {"id": "flashprod", "name_en": 'Flash / Production', "desc_en": 'One app with a FLASH / PROD switch: write the system image to a VX3 / VX4 (CM) board over USB, or run the production procedure. Includes a local OS library (~/Vertex-OS).', "name": "Flash / Produkcja", "desc": "Jedna aplikacja z przełącznikiem FLASH / PROD: zapis obrazu na płytkę VX3 / VX4 (CM) przez USB albo procedura produkcyjna. Z lokalną biblioteką plików OS (~/Vertex-OS).",
     "cmd": [PY, os.path.join(HERE, "tools", "flashprod", "launch.py")], "icon": "flash", "os": "linux"},
    {"id": "bambu", "name_en": 'Bambu Studio', "desc_en": 'Launch Bambu Studio, the slicer for Bambu Lab 3D printers (external app, installed separately).', "name": "Bambu Studio", "desc": "Uruchamia Bambu Studio, slicer do drukarek 3D Bambu Lab (zewnętrzna aplikacja, instalowana osobno).",
     "cmd": [PY, os.path.join(HERE, "tools", "bambu", "launch.py")], "icon": "bambu", "os": "linux"},
    {"id": "print3d", "name_en": '3D printing', "desc_en": 'Catalog of 3D-printable parts (GitHub + own STL), arranging parts on the plate with filament estimate, opening the layout in Bambu Studio, print history.', "name": "Druk 3D", "desc": "Katalog części do druku 3D (GitHub + własne STL), układanie na stole z szacunkiem filamentu, otwarcie układu w Bambu Studio, historia druków.",
     "cmd": [PY, os.path.join(HERE, "tools", "print3d", "launch.py")], "icon": "print3d", "os": "linux"},
]
BY_ID = {t["id"]: t for t in TOOLS}


def public():
    return [{k: v for k, v in t.items() if k != "cmd"} | {"ready": "cmd" in t} for t in TOOLS]


def minimize_window():
    """Minimalizuje okno huba (nie zamyka). X11: xdotool (z ponowieniem, bo tuz po starcie narzedzia okno bywa przywracane), w razie braku wmctrl."""
    def hidden(wid):
        r = subprocess.run(["xprop", "-id", wid, "_NET_WM_STATE", "WM_STATE"], capture_output=True, text=True)
        return "HIDDEN" in r.stdout or "Iconic" in r.stdout
    def go():
        if shutil.which("xdotool"):
            ids = subprocess.run(["xdotool", "search", "--class", "krawwr-tools"], capture_output=True, text=True).stdout.split()
            for wid in ids:
                for _ in range(4):  # pierwsze wywolanie bywa pochloniete przez zdarzenie fokusu - ponawiamy co ~1 s
                    subprocess.run(["xdotool", "windowminimize", wid], capture_output=True)
                    time.sleep(1.0)
                    if not shutil.which("xprop") or hidden(wid): break
        elif shutil.which("wmctrl"):
            subprocess.run(["wmctrl", "-x", "-r", "krawwr-tools.krawwr-tools", "-b", "add,hidden"], capture_output=True)
    threading.Thread(target=go, daemon=True).start()


def restart_later(srv):
    def go():
        time.sleep(0.8)
        os.execv(PY, [PY, os.path.join(HERE, "hub.py"), "--port", str(srv.server_address[1]), "--reload"])
    threading.Thread(target=go, daemon=True).start()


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
        elif path == "/api/ui":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            self._json(200, srvbase.load_ui())
        elif path == "/appmenu.js":
            b = open(os.path.join(HERE, "tools", "appmenu.js"), "rb").read()
            self.send_response(200); self.send_header("Content-Type", "application/javascript")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        elif path.startswith("/api/app/"):
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            import appapi
            from urllib.parse import urlparse, parse_qs
            u = urlparse(self.path); r = appapi.handle("GET", u.path, {k: v[0] for k, v in parse_qs(u.query).items()}, {})
            self._json(*(r or (404, {"error": "not found"})))
        elif path == "/api/update/check":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            try:
                c = update_check(); c.pop("info"); self._json(200, c)
            except Exception as ex: self._json(200, {"error": f"Nie mozna sprawdzic: {ex}", "current": local_version()})
        elif path == "/api/update/status":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            self._json(200, api_status())
        elif path == "/api/tools":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            LAST_PING[0] = time.time(); self._json(200, {"tools": public()})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._ok_req() or self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
        if self.path == "/api/ui":
            try: srvbase.save_ui(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}"))
            except Exception as ex: return self._json(400, {"error": str(ex)})
            return self._json(200, srvbase.load_ui())
        if self.path.startswith("/api/app/"):
            import appapi
            try: b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except Exception: b = {}
            r = appapi.handle("POST", self.path, {}, b)
            return self._json(*(r or (404, {"error": "not found"})))
        if self.path == "/api/minimize":
            minimize_window(); return self._json(200, {"ok": True})
        if self.path == "/api/update/apply":
            if UPD["busy"]: return self._json(409, {"error": "aktualizacja juz trwa"})
            UPD["busy"] = True
            try:
                try: comp = (json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")).get("component")
                except Exception: comp = None
                if comp in (None, "", "all"): comp = None      # wszystko: cala paczka
                elif comp != "hub" and comp not in TOOL_IDS: raise ValueError("nieznany skladnik")
                r = update_apply(comp)
                if r.get("updated") and comp in (None, "hub"): restart_later(self.server)   # sam hub/calosc = restart huba; narzedzie dziala dalej do zamkniecia
                UPD["busy"] = False; return self._json(200, r)
            except Exception as ex:
                UPD["busy"] = False; return self._json(500, {"error": f"{type(ex).__name__}: {ex}"})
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
    ap.add_argument("--reload", action="store_true", help="restart po aktualizacji: bez nowego okna (otwarte okno samo sie odswiezy)")
    a = ap.parse_args()
    if not a.no_browser and not a.reload and appwin.hub_running():   # hub juz dziala: wynies jego okno na wierzch zamiast startowac kolejny
        appwin.back_to_hub(); return
    srv = None
    for p in range(a.port, a.port + 5):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), H); break
        except OSError: continue
    if not srv: sys.exit("Brak wolnego portu.")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print("KraWWR Tools:", url)
    if not a.no_browser:
        LAST_PING[0] = time.time() + 20
        if not a.reload: threading.Timer(0.4, lambda: appwin.open_window(url, "hub", "1100,760", wm_class="krawwr-tools")).start()
        threading.Thread(target=watchdog, args=(srv, 25), daemon=True).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
