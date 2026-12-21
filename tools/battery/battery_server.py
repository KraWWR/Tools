#!/usr/bin/env python3
"""Battery Tool - lokalny serwer: obsluguje porty szeregowe (pyserial) i serwuje interfejs (index.html).

Uruchomienie:  python battery_server.py   (otworzy przegladarke pod http://127.0.0.1:8765)
Wymaga tylko pyserial. Dziala w kazdej przegladarce (takze Firefox), bo port czyta Python, nie przegladarka.
Serwer slucha WYLACZNIE na 127.0.0.1 i wymaga losowego tokenu (ochrona przed obcymi stronami).
"""
import argparse, json, os, secrets, shutil, subprocess, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    sys.exit("Brak modulu pyserial. Zainstaluj:  python -m pip install pyserial")

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = secrets.token_urlsafe(24)
LAST_PING = [time.time()]
HOME = os.path.expanduser("~")
if sys.stdout is None or sys.stderr is None:       # uruchomienie przez pythonw (bez konsoli) -> log do pliku
    sys.stdout = sys.stderr = open(os.path.join(HERE, "battery-tool.log"), "a", buffering=1)
PORTS = {}          # id -> {"ser":Serial,"lock":Lock,"name":str}
PORTS_LOCK = threading.Lock()
NEXT_ID = [1]


def list_ports():
    out = []
    for p in sorted(serial.tools.list_ports.comports(), key=lambda x: x.device):
        if (p.hwid or "n/a") == "n/a": continue          # wbudowane /dev/ttyS* bez urzadzenia - nie sa miernikami
        out.append({"device": p.device, "desc": p.description or "", "hwid": p.hwid or ""})
    return out


def api_open(d):
    dev = d["device"]
    for e in PORTS.values():
        if e["name"] == dev:
            raise RuntimeError(f"{dev} jest juz otwarty")
    ser = serial.Serial(dev, baudrate=int(d.get("baud", 9600)), bytesize=8, parity="N", stopbits=1, timeout=0.2)
    with PORTS_LOCK:
        pid = NEXT_ID[0]; NEXT_ID[0] += 1
        PORTS[pid] = {"ser": ser, "lock": threading.Lock(), "name": dev}
    return {"id": pid}


def api_send(d):
    e = PORTS[int(d["id"])]
    with e["lock"]:
        e["ser"].write((d["cmd"] + "\r\n").encode())
    return {}


def api_query(d):
    e = PORTS[int(d["id"])]
    timeout = float(d.get("timeout", 2.0))
    with e["lock"]:
        ser = e["ser"]
        ser.reset_input_buffer()
        ser.write((d["cmd"] + "\r\n").encode())
        buf = b""; t0 = time.time()
        while time.time() - t0 < timeout:
            chunk = ser.read(256)
            if chunk:
                buf += chunk
                if b"\n" in buf and buf.strip():
                    time.sleep(0.03); buf += ser.read(256); break
        return {"resp": buf.decode(errors="ignore").strip()}


def api_close(d):
    with PORTS_LOCK:
        e = PORTS.pop(int(d["id"]), None)
    if e:
        try: e["ser"].close()
        except Exception: pass
    return {}


def api_save(d):
    """Zapis CSV/PNG do ~/Downloads (okno --app nie pokazuje pobierania z przegladarki, wiec zapisujemy sami)."""
    import base64, re
    name = os.path.basename(str(d.get("name", ""))); name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".csv", ".png") or not name: raise ValueError("niedozwolona nazwa/rozszerzenie")
    data = base64.b64decode(d["b64"]) if "b64" in d else str(d.get("text", "")).encode("utf-8")
    if len(data) > 50 * 1024 * 1024: raise ValueError("plik za duzy")
    folder = str(d.get("dir") or "") or os.path.join(os.path.expanduser("~"), "Downloads")
    folder = os.path.realpath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        if d.get("dir"): raise ValueError("Folder nie istnieje: " + folder)
        os.makedirs(folder, exist_ok=True)
    if not os.access(folder, os.W_OK): raise ValueError("Brak prawa zapisu do folderu: " + folder)
    base, k, path = os.path.splitext(name)[0], 1, os.path.join(folder, name)
    while os.path.exists(path): k += 1; path = os.path.join(folder, f"{base}_{k}{ext}")
    with open(path, "wb") as f: f.write(data)
    return {"path": path}


sys.path.insert(0, os.path.dirname(HERE))
try:
    import updater
    _uc, _ua = (lambda: updater.api_check("battery")), (lambda: updater.api_apply("battery"))
except ImportError:
    _uc, _ua = (lambda: {"unsupported": True}), None


def api_update_apply(d):
    if not _ua: raise ValueError("Aktualizacja niedostepna")
    return _ua()


try:
    sys.path.insert(0, os.path.dirname(HERE)); import srvbase as _sb
    _load_ui = _sb.load_ui
except Exception:
    _load_ui = lambda: {"lang": "pl", "theme": "dark"}

def api_dirs(d):
    """Lista folderow do wyboru miejsca zapisu (tylko katalogi)."""
    return _sb.browse(d.get("path") or os.path.join(os.path.expanduser("~"), "Downloads"), None, True)


def api_ui(d):
    if d.get("lang") or d.get("theme"): _sb.save_ui(d)
    return _load_ui()


ROUTES = {"/api/dirs": api_dirs, "/api/ui": api_ui, "/api/update/check": lambda d: _uc(), "/api/update/apply": api_update_apply, "/api/save": api_save, "/api/open": api_open, "/api/send": api_send, "/api/query": api_query, "/api/close": api_close, "/api/back": lambda d: {"ok": __import__("appwin").back_to_hub()}}


class H(BaseHTTPRequestHandler):
    server_version = "BatteryTool"

    def log_message(self, *a): pass

    def _host_ok(self):
        return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if not self._host_ok(): return self._json(403, {"error": "host"})
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            html = open(os.path.join(HERE, "index.html"), "rb").read().replace(b"__BACKEND_TOKEN__", TOKEN.encode())
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html))); self.send_header("Cache-Control", "no-store")
            self.end_headers(); self.wfile.write(html)
        elif path == "/i18n.js":
            b = open(os.path.join(os.path.dirname(HERE), "i18n.js"), "rb").read()
            self.send_response(200); self.send_header("Content-Type", "application/javascript")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        elif path == "/appmenu.js":
            b = open(os.path.join(os.path.dirname(HERE), "appmenu.js"), "rb").read()
            self.send_response(200); self.send_header("Content-Type", "application/javascript")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        elif path.startswith("/api/app/"):
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            import appapi
            from urllib.parse import urlparse, parse_qs
            u = urlparse(self.path); r = appapi.handle("GET", u.path, {k: v[0] for k, v in parse_qs(u.query).items()}, {})
            self._json(*(r or (404, {"error": "not found"})))
        elif path == "/api/ping":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            LAST_PING[0] = time.time(); self._json(200, {})
        elif path == "/api/ports":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            self._json(200, {"ports": list_ports()})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != TOKEN:
            return self._json(403, {"error": "token"})
        if self.path.startswith("/api/app/"):
            import appapi
            try: b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except Exception: b = {}
            return self._json(*(appapi.handle("POST", self.path, {}, b) or (404, {"error": "not found"})))
        fn = ROUTES.get(self.path)
        if not fn: return self._json(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            self._json(200, fn(json.loads(self.rfile.read(n) or b"{}")))
        except Exception as ex:
            self._json(500, {"error": f"{type(ex).__name__}: {ex}"})


def find_app_browser():
    """Przegladarka Chromium (Edge/Chrome/Chromium/Brave) do trybu okna aplikacji (--app). Snap pomijamy."""
    cands = []
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if not base: continue
            cands += [os.path.join(base, r) for r in (
                r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                r"BraveSoftware\Brave-Browser\Application\brave.exe")]
    elif sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"]
    else:
        for n in ("google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable", "brave-browser", "chromium", "chromium-browser"):
            w = shutil.which(n)
            if w: cands.append(w)
        cands.append(os.path.join(HOME, "opt/chrome/opt/google/chrome/chrome"))
    for c in cands:
        if c and os.path.isfile(c) and not os.path.realpath(c).startswith("/snap/") and "/snap/" not in c:
            return c
    return None


def open_window(url):
    try:                                     # wspolny modul (gdy uruchomione w paczce KraWWR Tools)
        sys.path.insert(0, os.path.join(HERE, "..", ".."))
        import appwin
        appwin.open_window(url, "battery", "1440,920", wm_class="krawwr-battery", icon=os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.svg")); return
    except ImportError:
        pass
    exe = find_app_browser()
    if exe:
        prof = os.path.join(HOME, ".battery-tool", "profile")
        os.makedirs(prof, exist_ok=True)
        try:
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={prof}", "--window-size=1440,920",
                              "--no-first-run", "--no-default-browser-check"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception as ex:
            print("Nie udalo sie otworzyc okna aplikacji:", ex)
    webbrowser.open(url)


def watchdog(srv, timeout):
    """Konczy serwer, gdy okno/karta zostanie zamknieta (brak sygnalu 'ping' dluzej niz timeout)."""
    while True:
        time.sleep(2)
        if time.time() - LAST_PING[0] > timeout:
            print("Okno zamkniete - koncze."); srv.shutdown(); return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--keep", action="store_true", help="nie zamykaj serwera po zamknieciu okna")
    a = ap.parse_args()
    srv = None
    for p in range(a.port, a.port + 20):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), H); break
        except OSError: continue
    if not srv: sys.exit("Nie znaleziono wolnego portu.")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Battery Tool dziala: {url}\nZamknij to okno (albo Ctrl+C), zeby zakonczyc.")
    if not a.no_browser:
        threading.Timer(0.6, lambda: open_window(url)).start()
    if not a.keep and not a.no_browser:
        LAST_PING[0] = time.time() + 20              # czas na start okna
        threading.Thread(target=watchdog, args=(srv, 60), daemon=True).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        for e in list(PORTS.values()):
            try: e["ser"].close()
            except Exception: pass


if __name__ == "__main__":
    main()
