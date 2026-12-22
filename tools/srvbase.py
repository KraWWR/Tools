"""Wspolna baza serwerow lokalnych (Flashowanie, Procedura produkcyjna): token, watchdog okna, przegladarka plikow.

Serwer slucha WYLACZNIE na 127.0.0.1, sprawdza naglowek Host i wymaga losowego tokenu.
"""
import re, json, os, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import appwin  # noqa: E402
sys.path.insert(0, HERE)
try:
    import updater  # noqa: E402
except ImportError:  # samodzielna paczka narzedzia: bez aktualizacji
    class updater:  # noqa: N801
        api_check = staticmethod(lambda c=None: {"unsupported": True})
        api_apply = staticmethod(lambda c=None: (_ for _ in ()).throw(RuntimeError("niedostepne")))

TOKEN = secrets.token_urlsafe(24)
LAST_PING = [time.time()]
DATA = appwin.DATA


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg); self.code = code


def load_cfg(name):
    try:
        with open(os.path.join(DATA, name + ".json")) as f: return json.load(f)
    except Exception:
        return {}


ACCENTS = ("orange", "blue", "green", "yellow", "white")


def _accent(a):
    """Akcent: nazwa z ACCENTS albo wlasny kolor #rrggbb (z tabeli kolorow / wybor wlasny)."""
    if a in ACCENTS: return a
    if isinstance(a, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", a): return a.lower()
    return "orange"


def _ui(d):
    return {"lang": "en" if d.get("lang") == "en" else "pl", "theme": "light" if d.get("theme") == "light" else "dark",
            "accent": _accent(d.get("accent"))}


def load_ui():
    """Ustawienia wygladu z huba (motyw, jezyk): ~/.glamox-tools/ui.json."""
    d = load_cfg("ui")
    return _ui(d)


def save_ui(d):
    old = load_cfg("ui")
    if "accent" not in d: d = dict(d, accent=old.get("accent"))
    save_cfg("ui", _ui(d))


def save_cfg(name, cfg):
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, name + ".json"), "w") as f: json.dump(cfg, f)


def browse(path, exts=None, dirs_only=False):
    """Lista katalogu do wyboru pliku/folderu w oknie (przegladarka nie zna sciezek lokalnych)."""
    raw = (path or "").strip().strip("\"'")
    p = os.path.realpath(os.path.expanduser(raw or "~")); extra = {}
    if raw and os.path.isfile(p): extra["file"] = os.path.basename(p); p = os.path.dirname(p)   # wklejona sciezka pliku -> folder + nazwa
    elif raw and not os.path.isdir(p): extra["missing"] = True
    if not os.path.isdir(p): p = os.path.expanduser("~")
    ents = []
    try:
        for n in sorted(os.listdir(p), key=str.lower):
            if n.startswith("."): continue
            fp = os.path.join(p, n)
            if os.path.isdir(fp): ents.append({"name": n, "dir": True})
            elif not dirs_only and (not exts or n.lower().endswith(tuple(exts))):
                try: ents.append({"name": n, "dir": False, "size": os.path.getsize(fp)})
                except OSError: pass
    except PermissionError:
        raise ApiError("Brak dostepu do folderu")
    ents.sort(key=lambda e: (not e["dir"],))
    return {"path": p, "parent": os.path.dirname(p) if p != "/" else None, "entries": ents[:1000], **extra}


def run(name, html_file, get, post, wm_class, port, size="1100,780", on_exit=None, static=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=port)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    page = open(html_file, "rb").read()
    COMP = os.path.basename(os.path.dirname(os.path.abspath(html_file)))  # id narzedzia = nazwa katalogu
    shared = {"/shared.css": ("text/css", open(os.path.join(HERE, "shared.css"), "rb").read()),
              "/shared.js": ("application/javascript", open(os.path.join(HERE, "shared.js"), "rb").read()),
              "/i18n.js": ("application/javascript", open(os.path.join(HERE, "i18n.js"), "rb").read()),
              "/appmenu.js": ("application/javascript", open(os.path.join(HERE, "appmenu.js"), "rb").read())}
    for _p, _f in (static or {}).items():  # dodatkowe pliki statyczne narzedzia (np. biblioteki JS), tylko do odczytu
        shared[_p] = ("application/javascript", open(_f, "rb").read())

    class H(BaseHTTPRequestHandler):
        def log_message(self, *x): pass

        def _send(self, code, body, ctype):
            self.send_response(code); self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "no-store")
            self.end_headers(); self.wfile.write(body)

        def _json(self, code, obj): self._send(code, json.dumps(obj).encode(), "application/json")

        def _host_ok(self): return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

        def _api(self, fn, body):
            if not self._host_ok() or self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            u = urlparse(self.path)
            LAST_PING[0] = time.time()
            try:
                q = {k: v[0] for k, v in parse_qs(u.query).items()}
                if u.path == "/api/ping": return self._json(200, {"ok": True})
                if u.path == "/api/ls":
                    return self._json(200, browse(q.get("path"), (q.get("exts") or "").split(",") if q.get("exts") else None,
                                                  q.get("dirs") == "1"))
                if u.path == "/api/back": return self._json(200, {"ok": appwin.back_to_hub()})
                if u.path == "/api/ui":
                    if body: save_ui(body)
                    return self._json(200, load_ui())
                if u.path.startswith("/api/app/"):
                    import appapi
                    r = appapi.handle("POST" if body is not None else "GET", u.path, q, body or {})
                    if r: return self._json(*r)
                if u.path == "/api/update/check": return self._json(200, updater.api_check(COMP))
                if u.path == "/api/update/apply":
                    try: return self._json(200, updater.api_apply(COMP))
                    except Exception as e: return self._json(500, {"error": str(e)})
                r = fn(u.path, q, body)
                if isinstance(r, tuple):                      # (kod, typ, bajty[, naglowki]) - odpowiedz binarna
                    self.send_response(r[0]); self.send_header("Content-Type", r[1])
                    self.send_header("Content-Length", str(len(r[2]))); self.send_header("Cache-Control", "no-store")
                    for k, v in (r[3] if len(r) > 3 else {}).items(): self.send_header(k, str(v))
                    self.end_headers(); self.wfile.write(r[2]); return
                self._json(200, r)
            except ApiError as e: self._json(e.code, {"error": str(e)})
            except Exception as e: self._json(500, {"error": f"{type(e).__name__}: {e}"})

        def do_GET(self):
            if not self._host_ok(): return self._json(403, {"error": "host"})
            p = urlparse(self.path).path
            if p in ("/", "/index.html"):
                return self._send(200, page.replace(b"__TOKEN__", TOKEN.encode()), "text/html; charset=utf-8")
            if p in shared: return self._send(200, shared[p][1], shared[p][0])
            self._api(get, None)

        def do_POST(self):
            try: body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except Exception: body = {}
            self._api(post, body)

    srv = None
    for p in range(a.port, a.port + 10):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), H); break
        except OSError: continue
    if not srv: sys.exit("Brak wolnego portu.")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"{name}: {url}")

    def watchdog():
        while time.time() - LAST_PING[0] < 25: time.sleep(2)
        srv.shutdown()
    if not a.no_browser:
        LAST_PING[0] = time.time() + 20
        _tdir = os.path.dirname(os.path.abspath(html_file))
        appwin.ensure_launcher(wm_class, name, "KraWWR Tools", os.path.join(_tdir, "icon.svg"), os.path.join(_tdir, "launch.py"))   # brak skrotu = ogolna zebatka w docku
        threading.Timer(0.4, lambda: appwin.open_window(url, wm_class, size, wm_class=wm_class, icon=os.path.join(_tdir, "icon.svg"))).start()
        threading.Thread(target=watchdog, daemon=True).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        if on_exit: on_exit()
