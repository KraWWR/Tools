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


_ADB = []


def find_adb():
    """Najnowszy znaleziony adb (rozne wersje adb nawzajem restartuja sobie serwer i rozlaczaja tablet)."""
    if os.environ.get("ADB"): return os.environ["ADB"]
    if _ADB: return _ADB[0]
    import glob
    c = [x for x in [shutil.which("adb")] + glob.glob(os.path.expanduser("~/scrcpy/*/adb*")) + glob.glob(os.path.expanduser("~/Android/Sdk/platform-tools/adb")) if x and os.access(x, os.X_OK) and os.path.isfile(x)]
    def ver(x):
        try:
            m = re.search(r"Version (\d+)\.(\d+)\.(\d+)", subprocess.run([x, "version"], capture_output=True, text=True, timeout=5).stdout)
            return tuple(map(int, m.groups())) if m else (0,)
        except Exception: return (0,)
    best = max(c, key=ver) if c else None
    if best: _ADB.append(best)
    return best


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
    srvbase.save_cfg("tablet", {**srvbase.load_cfg("tablet"), "host": host, "user": user, "adb_port": port})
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


def pinch_script(W, H, steps=12):
    """Skrypt sh dla tabletu: dwa palce daleko od siebie schodza sie do srodka (uszczypniecie) - w aplikacji Glamox wraca to do jej menu.
    `adb shell input` nie umie wielodotyku, wiec zdarzenia (protokol MT typ B) wysylane sa przez sendevent do wykrytego ekranu dotykowego;
    zakres wspolrzednych (max X/Y) tablet podaje przez getevent -p."""
    cx, cy = W // 2, H // 2; r0, r1 = int(W * .34), int(W * .035)
    pt = lambda v, ax: f"$(({v}*{'MX' if ax == 'x' else 'MY'}/{W if ax == 'x' else H}))"
    L = ['D=;MP=;for e in /dev/input/event*; do P=$(getevent -p $e 2>&1); case "$P" in *"0035  : value"*) D=$e; MP="$P"; break;; esac; done; [ -z "$D" ] && exit 1',
         "MX=$(echo \"$MP\" | grep '0035  : value' | head -1 | sed 's/.*max \\([0-9]*\\).*/\\1/')",
         "MY=$(echo \"$MP\" | grep '0036  : value' | head -1 | sed 's/.*max \\([0-9]*\\).*/\\1/')",
         '[ -z "$MX" ] && exit 1', 'E() { sendevent $D $1 $2 $3; }']
    def pair(r, first=False):
        out = []
        for slot, sx in ((0, cx - r), (1, cx + r)):
            out += [f"E 3 47 {slot}"] + ([f"E 3 57 {100 + slot}"] if first else []) + [f"E 3 53 {pt(sx, 'x')}"] + ([f"E 3 54 {pt(cy, 'y')}"] if first else [])
        return out + ["E 0 0 0"]
    L += pair(r0, True)[:-1] + ["E 1 330 1", "E 0 0 0"]
    for i in range(1, steps + 1): L += pair(r0 + (r1 - r0) * i // steps)
    L += ["E 3 47 0", "E 3 57 -1", "E 3 47 1", "E 3 57 -1", "E 1 330 0", "E 0 0 0"]
    return "; ".join(L)


def send_input(d):
    if not S["host"]: raise ApiError("Najpierw polacz z tabletem")
    exe = find_adb()
    if not exe: raise ApiError("Brak programu adb (sudo apt install adb)")
    t = d.get("type"); W, H = max(S["w"], 1), max(S["h"], 1)
    if t == "tap": args = ["input", "tap", num(d["x"], 0, W), num(d["y"], 0, H)]
    elif t == "swipe": args = ["input", "swipe", num(d["x"], 0, W), num(d["y"], 0, H), num(d["x2"], 0, W), num(d["y2"], 0, H), num(d.get("ms", 300), 50, 3000)]
    elif t == "key":
        k = int(d["code"])
        if not 0 < k < 300: raise ApiError("Zly kod klawisza")
        args = ["input", "keyevent", str(k)]
    elif t == "pinch": args = [pinch_script(W, H)]
    elif t == "text":
        txt = str(d.get("text", ""))[:200].replace(" ", "%s")
        if not txt: return {"ok": True}
        args = ["input", "text", "'" + txt.replace("'", "'\\''") + "'"]
    else: raise ApiError("Nieznane polecenie")
    tgt = f"{S['host']}:{S['adb_port']}"
    # adb zwraca kod 255 / pusty wynik na tych tabletach (znany blad), wiec o powodzeniu wiemy tylko z braku bledu polaczenia
    try: r = subprocess.run([exe, "-s", tgt, "shell"] + args, capture_output=True, text=True, timeout=25 if t == "pinch" else 8)
    except subprocess.TimeoutExpired: return {"ok": True, "rc": None, "note": "adb nie odpowiedzial w czasie"}
    err = ((r.stderr or "") + (r.stdout or "")).strip()
    if "not found" in err or "offline" in err or "unauthorized" in err or "no devices" in err:
        adb("connect", tgt, timeout=8)
        r = subprocess.run([exe, "-s", tgt, "shell"] + args, capture_output=True, text=True, timeout=25 if t == "pinch" else 8)
        err = ((r.stderr or "") + (r.stdout or "")).strip()
    return {"ok": True, "rc": r.returncode, "err": err[:200], "adb": exe}


# ---- swiezy tablet przez kabel USB: instalacja APK + wlaczenie ADB przez siec ----
U = {"log": [], "running": False}
SERIAL_RE = re.compile(r"^[A-Za-z0-9._:\-]{1,64}$")


def ulog(m):
    with LOCK: U["log"].append(m)


def usb_devices():
    if not find_adb(): return {"adb": None, "devices": []}
    r = adb("devices", "-l", timeout=15); out = []
    for ln in (r.stdout or "").splitlines()[1:]:
        p = ln.split()
        if len(p) < 2: continue
        m = re.search(r"model:(\S+)", ln)
        out.append({"serial": p[0], "state": p[1], "model": m.group(1) if m else "", "usb": ":" not in p[0]})
    return {"adb": find_adb(), "devices": out}


def usb_setup_run(serial, apks, tcpip, awake, launch):
    def sh(*a, t=60):
        return adb("-s", serial, *a, timeout=t)
    try:
        ulog(f"Tablet: {serial}")
        for a in apks:
            ulog(f"Instaluje {os.path.basename(a)} ...")
            try: r = sh("install", "-r", "-g", "-d", a, t=600)
            except subprocess.TimeoutExpired: ulog("  BLAD: przekroczono czas instalacji"); continue
            o = ((r.stdout or "") + (r.stderr or "")).strip().replace("\n", " ")
            ulog("  OK" if "Success" in o else "  BLAD: " + o[:300])
        if awake:
            sh("shell", "settings", "put", "global", "stay_on_while_plugged_in", "7"); ulog("Ekran nie gasnie na zasilaniu: OK")
        if launch:
            for a in apks:
                m = re.match(r"^(com\.[a-z0-9_.]+?)-\d", os.path.basename(a))
                if m and "touchpanel" in m.group(1):
                    sh("shell", "monkey", "-p", m.group(1), "-c", "android.intent.category.LAUNCHER", "1"); ulog("Uruchomiono " + m.group(1))
        if tcpip:
            r = sh("tcpip", "5555"); ulog("ADB przez siec (port 5555): " + ((r.stdout or r.stderr or "").strip() or "OK"))
            time.sleep(2)
            r = sh("shell", "ip", "-f", "inet", "addr", "show", "wlan0"); m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", r.stdout or "")
            if not m:
                r = sh("shell", "ip", "-f", "inet", "addr", "show", "eth0"); m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", r.stdout or "")
            ulog("Adres IP tabletu: " + (m.group(1) if m else "nie udalo sie odczytac (sprawdz w Ustawieniach)"))
        ulog("GOTOWE. Odlacz kabel i polacz sie przez IP w kroku 1.")
    except Exception as e:
        ulog(f"BLAD: {type(e).__name__}: {e}")
    finally:
        with LOCK: U["running"] = False


def usb_setup(d):
    if not find_adb(): raise ApiError("Brak programu adb (sudo apt install adb)")
    serial = str(d.get("serial", ""))
    if not SERIAL_RE.match(serial) or serial not in [x["serial"] for x in usb_devices()["devices"] if x["state"] == "device"]:
        raise ApiError("Wybrany tablet nie jest gotowy (stan 'device'). Odblokuj ekran i zaakceptuj zgode na tablecie.")
    apks = [os.path.realpath(a) for a in d.get("apks", [])][:20]
    for a in apks:
        if not a.lower().endswith(".apk") or not os.path.isfile(a): raise ApiError("Nie ma pliku APK: " + a)
    with LOCK:
        if U["running"]: raise ApiError("Trwa juz konfiguracja")
        U.update(running=True, log=[])
    if apks: srvbase.save_cfg("tablet", {**srvbase.load_cfg("tablet"), "apks": apks})
    threading.Thread(target=usb_setup_run, args=(serial, apks, bool(d.get("tcpip", True)), bool(d.get("awake", True)), bool(d.get("launch", True))), daemon=True).start()
    return {"ok": True}


def get(path, q, _b):
    if path == "/api/state":
        return {"status": S["status"], "host": S["host"], "w": S["w"], "h": S["h"], "adb": find_adb(), "cfg": {k: v for k, v in srvbase.load_cfg("tablet").items()}}
    if path == "/api/usb": return usb_devices()
    if path == "/api/usb/log":
        with LOCK: return {"log": U["log"][int(q.get("from", 0)):], "n": len(U["log"]), "running": U["running"]}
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
    if path == "/api/usb/setup": return usb_setup(b)
    raise ApiError("not found", 404)


def main():
    srvbase.run("Sterowanie tabletem", os.path.join(HERE, "index.html"), get, post, "krawwr-tablet", 8773, "1320,880")


if __name__ == "__main__":
    main()
