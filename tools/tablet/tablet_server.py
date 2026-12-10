#!/usr/bin/env python3
"""Sterowanie tabletem Glamox: podglad ekranu (zrzuty z API panelu Glamox, port 8080) + sterowanie przez ADB (tap/swipe/klawisze/tekst).

Haslo do panelu Glamox wpisuje uzytkownik i jest trzymane tylko w pamieci. Wymaga programu adb na komputerze.
"""
import base64, hashlib, json, os, re, shutil, socket, ssl, struct, subprocess, sys, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import srvbase  # noqa: E402
from srvbase import ApiError  # noqa: E402

CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
API_PORT = 8080
S = {"host": "", "user": "admin", "password": "", "scheme": None, "adb_port": 5555, "jwt": None, "exp": 0,
     "frame": None, "hash": "", "w": 0, "h": 0, "status": "rozlaczony", "gen": 0}
LOCK = threading.Lock()
HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,62}$")


def find_adb():
    return os.environ.get("ADB") or shutil.which("adb")


def tcp_open(host, port, t=3):
    try:
        with socket.create_connection((host, port), timeout=t): return True
    except OSError: return False


def api(scheme, host, path, body=None, jwt=None, timeout=8):
    req = urllib.request.Request(f"{scheme}://{host}:{API_PORT}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + jwt} if jwt else {})})
    return json.loads(urllib.request.urlopen(req, timeout=timeout, context=CTX if scheme == "https" else None).read())


def login(host, user, pw, schemes):
    last = None
    for sc in schemes:
        try:
            d = api(sc, host, "/api/auth/login", {"credentials": {"username": user, "password": pw}}, timeout=6)
            if d.get("authenticated"): return sc, d["jwt"], d["expiresAt"] / 1000
            last = "Panel Glamox odrzucil login lub haslo"
        except urllib.error.HTTPError as e: last = f"Panel Glamox odrzucil login lub haslo (HTTP {e.code})"
        except Exception as e: last = f"{type(e).__name__}: {e}"
    raise ApiError(last or "brak odpowiedzi")


def adb(*a, timeout=10):
    exe = find_adb()
    return subprocess.run([exe, *a], capture_output=True, text=True, timeout=timeout) if exe else None


def adb_state(host, port):
    """none | device | unauthorized | offline | adb-missing | no-port"""
    if not find_adb(): return "adb-missing"
    if not tcp_open(host, port): return "no-port"
    try:
        adb("connect", f"{host}:{port}", timeout=8)
        r = adb("-s", f"{host}:{port}", "get-state", timeout=6)
        out = ((r.stdout or "") + (r.stderr or "")).strip().lower()
    except Exception: return "offline"
    for k in ("unauthorized", "offline", "device"):
        if k in out: return k
    return "offline"


def diagnose(host, user, pw, port):
    ck = []
    a_ok = tcp_open(host, API_PORT)
    ck.append({"id": "api", "ok": a_ok, "title": f"Panel Glamox na tablecie (port {API_PORT})",
               "fix": "" if a_ok else "Brak odpowiedzi. Sprawdz: zasilanie tabletu, czy komputer i tablet sa w tej samej sieci (bez izolacji klientow), poprawny adres IP, i czy na tablecie dziala aplikacja Glamox (otwarta na ekranie)."})
    if a_ok:
        try:
            login(host, user, pw, ("https", "http")); ck.append({"id": "login", "ok": True, "title": "Logowanie do panelu Glamox", "fix": ""})
        except ApiError as e:
            ck.append({"id": "login", "ok": False, "title": "Logowanie do panelu Glamox", "fix": f"{e}. Wpisz haslo administratora panelu tabletu (to samo, ktorym logujesz sie do ustawien aplikacji Glamox)."})
    st = adb_state(host, port)
    fixes = {"adb-missing": "Na komputerze brakuje programu adb. Ubuntu/Debian: sudo apt install adb",
             "no-port": f"Port {port} na tablecie jest zamkniety. Na tablecie wlacz debugowanie ADB przez siec (instrukcja obok, krok 3).",
             "unauthorized": "Tablet czeka na zgode. Na tablecie pojawi sie okno 'Zezwolic na debugowanie USB?' - zaznacz 'Zawsze zezwalaj z tego komputera' i dotknij Zezwalaj (krok 4).",
             "offline": "Polaczenie ADB jest w stanie offline. Na tablecie wylacz i wlacz ponownie debugowanie USB/ADB, potem polacz jeszcze raz."}
    ck.append({"id": "adb", "ok": st == "device", "title": "Sterowanie przez ADB (dotyk, klawisze)", "fix": fixes.get(st, ""), "state": st})
    return ck


def poller(gen):
    while True:
        with LOCK:
            if S["gen"] != gen: return
            host, user, pw = S["host"], S["user"], S["password"]
        try:
            if not S["jwt"] or time.time() > S["exp"] - 60:
                sc, S["jwt"], S["exp"] = login(host, user, pw, [S["scheme"]] if S["scheme"] else ("https", "http")); S["scheme"] = sc
            d = api(S["scheme"], host, f"/api/tablet-management/state?ts={int(time.time()*1000)}", jwt=S["jwt"], timeout=6)
            ss = (d.get("runningState") or {}).get("screenshot")
            if ss:
                png = base64.b64decode(ss); h = hashlib.md5(png).hexdigest()
                if len(png) > 2000 and h != S["hash"]:  # pomijaj puste/uciete klatki
                    w, hh = struct.unpack(">II", png[16:24])
                    with LOCK:
                        if S["gen"] != gen: return
                        S.update(frame=png, hash=h, w=w, h=hh)
            S["status"] = "polaczony"; time.sleep(0.08)
        except Exception as e:
            S["status"] = f"blad: {e}"; S["jwt"] = None; time.sleep(1.5)


def connect(d):
    host = str(d.get("host", "")).strip(); pw = str(d.get("password", "")); user = str(d.get("user") or "admin")
    port = int(d.get("adb_port") or 5555)
    if not HOST_RE.match(host): raise ApiError("Podaj poprawny adres IP tabletu")
    ck = diagnose(host, user, pw, port)
    with LOCK:
        S["gen"] += 1; gen = S["gen"]
        S.update(host=host, user=user, password=pw, adb_port=port, scheme=None, jwt=None, frame=None, hash="", w=0, h=0, status="laczenie...")
    srvbase.save_cfg("tablet", {"host": host, "user": user, "adb_port": port})
    if next((c for c in ck if c["id"] == "api"), {"ok": False})["ok"]:
        threading.Thread(target=poller, args=(gen,), daemon=True).start()
    return {"checks": ck}


def disconnect():
    with LOCK: S["gen"] += 1; S.update(frame=None, hash="", status="rozlaczony", password="", jwt=None)
    return {"ok": True}


def num(v, lo, hi):
    v = int(v)
    if not lo <= v <= hi: raise ApiError("Wspolrzedna poza ekranem")
    return str(v)


def send_input(d):
    if not S["host"]: raise ApiError("Najpierw polacz z tabletem")
    if not find_adb(): raise ApiError("Brak programu adb (sudo apt install adb)")
    t = d.get("type"); W, H = max(S["w"], 1), max(S["h"], 1)
    if t == "tap": args = ["tap", num(d["x"], 0, W), num(d["y"], 0, H)]
    elif t == "swipe": args = ["swipe", num(d["x"], 0, W), num(d["y"], 0, H), num(d["x2"], 0, W), num(d["y2"], 0, H), num(d.get("ms", 300), 50, 3000)]
    elif t == "key":
        k = int(d["code"])
        if not 0 < k < 300: raise ApiError("Zly kod klawisza")
        args = ["keyevent", str(k)]
    elif t == "text":
        txt = str(d.get("text", ""))[:200].replace(" ", "%s")
        if not txt: return {"ok": True}
        args = ["text", "'" + txt.replace("'", "'\\''") + "'"]
    else: raise ApiError("Nieznane polecenie")
    subprocess.Popen([find_adb(), "-s", f"{S['host']}:{S['adb_port']}", "shell", "input"] + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"ok": True}


def get(path, q, _b):
    if path == "/api/state":
        return {"status": S["status"], "host": S["host"], "w": S["w"], "h": S["h"], "adb": find_adb(), "cfg": srvbase.load_cfg("tablet")}
    if path == "/api/frame":
        with LOCK: png, h, w, hh = S["frame"], S["hash"], S["w"], S["h"]
        if not png: return (204, "text/plain", b"")
        if q.get("h") == h: return (304, "text/plain", b"")
        return (200, "image/png", png, {"X-Hash": h, "X-W": w, "X-H": hh})
    raise ApiError("not found", 404)


def post(path, q, b):
    if path == "/api/connect": return connect(b)
    if path == "/api/disconnect": return disconnect()
    if path == "/api/input": return send_input(b)
    raise ApiError("not found", 404)


def main():
    srvbase.run("Sterowanie tabletem", os.path.join(HERE, "index.html"), get, post, "krawwr-tablet", 8773, "1320,880")


if __name__ == "__main__":
    main()
