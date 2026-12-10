#!/usr/bin/env python3
"""KraWWR Tools - okno z lista narzedzi (DALI Tool, Pomiar baterii, ...). Klik uruchamia narzedzie w osobnym oknie.

Slucha tylko na 127.0.0.1, wymaga losowego tokenu. Zamyka sie po zamknieciu okna.
"""
import argparse, hashlib, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import appwin  # noqa: E402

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
    {"id": "flash", "name_en": 'Flashing', "desc_en": 'Write the system image to a VX3 / VX4 (CM) board over USB. The user selects the image.', "name": "Flashowanie", "desc": "Zapis obrazu systemu na płytkę VX3 / VX4 (CM) przez USB. Obraz wskazuje użytkownik.",
     "cmd": [PY, os.path.join(HERE, "tools", "flash", "launch.py")], "icon": "flash", "os": "linux"},
    {"id": "production", "name_en": 'Production procedure', "desc_en": 'Run the VX3 / VX4 production procedure from a package selected by the user.', "name": "Procedura produkcyjna", "desc": "Uruchamianie procedury produkcyjnej VX3 / VX4 z pakietu wskazanego przez użytkownika.",
     "cmd": [PY, os.path.join(HERE, "tools", "production", "launch.py")], "icon": "prod", "os": "linux"},
]
BY_ID = {t["id"]: t for t in TOOLS}


def public():
    return [{k: v for k, v in t.items() if k != "cmd"} | {"ready": "cmd" in t} for t in TOOLS]


# ---- aktualizacja: porownanie z downloads/version.json na stronie, pobranie paczki, weryfikacja sha256, podmiana plikow ----
BASE = "https://krawwr.github.io/Tools/downloads/"
SWAP = ["hub.py", "appwin.py", "hub", "tools", "wheels", "start.sh", "install.sh", "README.md", "VERSION"]
UPD = {"busy": False}


def local_version():
    try: return open(os.path.join(HERE, "VERSION")).read().split()[0]
    except Exception: return "dev"


def _get(url, limit):
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + "t=" + str(int(time.time())), headers={"User-Agent": "krawwr-tools-updater"})
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read(limit + 1)
    if len(b) > limit: raise RuntimeError("odpowiedz za duza")
    return b


def update_check():
    info = json.loads(_get(BASE + "version.json", 100000))
    if not re.fullmatch(r"[0-9a-f]{6,64}", str(info.get("version", ""))) or not re.fullmatch(r"[A-Za-z0-9._-]+\.zip", str(info.get("file", ""))):
        raise RuntimeError("niepoprawny version.json")
    cur = local_version()
    return {"current": cur, "latest": info["version"], "built": info.get("built", ""), "available": info["version"] != cur,
            "dev": os.path.isdir(os.path.join(HERE, ".git")), "info": info}


def update_apply():
    c = update_check()
    if c["dev"]: raise RuntimeError("To kopia deweloperska (jest .git) - aktualizacja wylaczona")
    if not c["available"]: return {"ok": True, "updated": False}
    info = c["info"]
    if not os.access(HERE, os.W_OK): raise RuntimeError("Brak prawa zapisu do " + HERE)
    stage = tempfile.mkdtemp(prefix=".update-", dir=HERE); backup = os.path.join(HERE, ".update-backup")
    try:
        data = _get(BASE + info["file"], 300 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != info.get("sha256") or len(data) != info.get("size"):
            raise RuntimeError("Suma kontrolna pobranej paczki sie nie zgadza - przerwano, nic nie zmieniono")
        zp = os.path.join(stage, "pkg.zip"); open(zp, "wb").write(data)
        new = os.path.join(stage, "new")
        with zipfile.ZipFile(zp) as z:
            for m in z.infolist():
                n = m.filename
                if m.is_dir(): continue
                if not n.startswith("krawwr-tools/") or ".." in n.split("/") or n.startswith("/"): raise RuntimeError("Niebezpieczna sciezka w paczce: " + n)
                dst = os.path.join(new, n[len("krawwr-tools/"):]); os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, "wb").write(z.read(m)); os.chmod(dst, (m.external_attr >> 16) & 0o777 or 0o644)
        for need in ("hub.py", "appwin.py", "VERSION", "hub/index.html"):
            if not os.path.isfile(os.path.join(new, need)): raise RuntimeError("Paczka niekompletna: brak " + need)
        if open(os.path.join(new, "VERSION")).read().split()[0] != info["version"]: raise RuntimeError("Wersja w paczce nie zgadza sie z version.json")
        r = subprocess.run([PY, "-m", "py_compile", os.path.join(new, "hub.py")], capture_output=True)
        if r.returncode: raise RuntimeError("Nowy hub.py nie przechodzi kontroli skladni")
        shutil.rmtree(backup, ignore_errors=True); os.makedirs(backup)
        moved = []
        try:
            for it in SWAP:
                src = os.path.join(new, it)
                if not os.path.exists(src): continue
                cur = os.path.join(HERE, it)
                if os.path.exists(cur): os.replace(cur, os.path.join(backup, it)); moved.append((it, True))
                else: moved.append((it, False))
                os.replace(src, cur)
        except Exception:
            for it, had in reversed(moved):  # cofniecie
                cur = os.path.join(HERE, it); shutil.rmtree(cur, ignore_errors=True) if os.path.isdir(cur) else (os.path.exists(cur) and os.remove(cur))
                if had: os.replace(os.path.join(backup, it), cur)
            raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"ok": True, "updated": True, "version": info["version"]}


def close_window():
    """Zamyka okno huba (proces Chromium z profilem 'hub'), potem konczy serwer. Szuka tylko procesu z naszym profilem."""
    marker = "--user-data-dir=" + os.path.join(appwin.DATA, "profiles", "hub")
    def go():
        time.sleep(0.4)
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                a = open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="ignore").split("\0")
                if marker in a and not any(x.startswith("--type=") for x in a): os.kill(int(pid), 15)
            except OSError: pass
        time.sleep(0.5); os._exit(0)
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
        elif path == "/api/update/check":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            try:
                c = update_check(); c.pop("info"); self._json(200, c)
            except Exception as ex: self._json(200, {"error": f"Nie mozna sprawdzic: {ex}", "current": local_version()})
        elif path == "/api/tools":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            LAST_PING[0] = time.time(); self._json(200, {"tools": public()})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._ok_req() or self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
        if self.path == "/api/close":
            close_window(); return self._json(200, {"ok": True})
        if self.path == "/api/update/apply":
            if UPD["busy"]: return self._json(409, {"error": "aktualizacja juz trwa"})
            UPD["busy"] = True
            try:
                r = update_apply()
                if r.get("updated"): restart_later(self.server)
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
    srv = None
    for p in range(a.port, a.port + 5):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), H); break
        except OSError: continue
    if not srv: sys.exit("Brak wolnego portu.")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print("KraWWR Tools:", url)
    if not a.no_browser:
        LAST_PING[0] = time.time() + 20
        if not a.reload: threading.Timer(0.4, lambda: appwin.open_window(url, "hub", "1100,760", wm_class="glamox-tools")).start()
        threading.Thread(target=watchdog, args=(srv, 25), daemon=True).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass


if __name__ == "__main__":
    main()
