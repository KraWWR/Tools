#!/usr/bin/env python3
"""Podglad z kamery drukarki Bambu Lab (tryb LAN).

* P1P / P1S / A1 / A1 mini: wlasny protokol JPEG po TLS, port 6000 (czysty Python, bez zaleznosci).
* X1 / X1C / X1E / P2S: strumien RTSPS, port 322 - wymaga programu ffmpeg.
Wymaga w drukarce trybu LAN i wlaczonej kamery; kod dostepu (8 znakow) jest na ekranie drukarki.
Status druku i sterowanie (pauza/wznow/stop, swiatlo komory): MQTT po TLS, port 8883 (wlasny minimalny klient, bez zaleznosci).
Kod dostepu trzymany w pamieci; zapis na dysk (0600) tylko po zaznaczeniu "Zapamietaj".
"""
import json, os, random, re, shutil, socket, ssl, struct, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import srvbase  # noqa: E402
from srvbase import ApiError  # noqa: E402

HOST_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,62}$")
CODE_RE = re.compile(r"^[A-Za-z0-9]{4,16}$")
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE
S = {"host": "", "code": "", "mode": "auto", "status": "rozlaczony", "err": "", "frame": None, "n": 0, "t": 0.0,
     "fps": 0.0, "w": 0, "h": 0, "gen": 0, "proto": "", "serial": "", "mq": "wylaczony", "pr": {}}
LOCK = threading.Lock()


def tcp_open(host, port, t=2.5):
    try:
        with socket.create_connection((host, port), timeout=t): return True
    except OSError: return False


def jpeg_size(b):
    """Wymiary z naglowka JPEG (SOFn)."""
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF: i += 1; continue
        m = b[i + 1]
        if m in (0xC0, 0xC1, 0xC2): return struct.unpack(">HH", b[i + 5:i + 9])[::-1]
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7: i += 2; continue
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return 0, 0


def push(gen, jpg):
    with LOCK:
        if S["gen"] != gen: return False
        now = time.time()
        S["fps"] = 0.8 * S["fps"] + 0.2 / max(now - S["t"], 1e-3) if S["t"] else 0.0
        S["frame"], S["t"], S["n"] = jpg, now, S["n"] + 1
        if S["n"] % 30 == 1: S["w"], S["h"] = jpeg_size(jpg)
        S["status"] = "polaczony"; S["err"] = ""
    return True


def alive(gen):
    with LOCK: return S["gen"] == gen


def set_err(gen, msg):
    with LOCK:
        if S["gen"] == gen: S["status"], S["err"] = "blad", msg


def worker_p1(gen, host, code):
    """Protokol kamery P1/A1: 80 B autoryzacji, potem [u32 dlugosc][12 B naglowka][JPEG]."""
    auth = struct.pack("<IIII", 0x40, 0x3000, 0, 0) + b"bblp".ljust(32, b"\0") + code.encode().ljust(32, b"\0")
    while alive(gen):
        try:
            with socket.create_connection((host, 6000), timeout=8) as raw, CTX.wrap_socket(raw, server_hostname=host) as s:
                s.settimeout(10); s.sendall(auth)
                buf = b""
                while alive(gen):
                    while len(buf) < 16:
                        d = s.recv(65536)
                        if not d: raise ConnectionError("drukarka zamknela polaczenie (zly kod dostepu albo kamera wylaczona?)")
                        buf += d
                    n = struct.unpack("<I", buf[:4])[0]
                    if n <= 0 or n > 8_000_000: raise ConnectionError("nieprawidlowa ramka")
                    buf = buf[16:]
                    while len(buf) < n:
                        d = s.recv(65536)
                        if not d: raise ConnectionError("przerwany strumien")
                        buf += d
                    jpg, buf = buf[:n], buf[n:]
                    if jpg[:2] == b"\xff\xd8" and jpg[-2:] == b"\xff\xd9": push(gen, jpg)
        except Exception as e:
            set_err(gen, f"{type(e).__name__}: {e}")
            for _ in range(30):
                if not alive(gen): return
                time.sleep(0.1)


def worker_x1(gen, host, code):
    """RTSPS przez ffmpeg -> MJPEG na stdout; ramki wycinane po znacznikach SOI/EOI."""
    url = f"rtsps://bblp:{code}@{host}:322/streaming/live/1"
    while alive(gen):
        p = None
        try:
            p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-rtsp_transport", "tcp", "-i", url, "-an", "-r", "10",
                                  "-q:v", "5", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            buf = b""
            while alive(gen):
                d = p.stdout.read1(65536)
                if not d: break
                buf += d
                while True:
                    a = buf.find(b"\xff\xd8")
                    b = buf.find(b"\xff\xd9", a + 2) if a >= 0 else -1
                    if a < 0 or b < 0: break
                    push(gen, buf[a:b + 2]); buf = buf[b + 2:]
                if len(buf) > 8_000_000: buf = b""
            err = (p.stderr.read() or b"").decode("utf-8", "replace").strip().splitlines()
            if alive(gen): set_err(gen, "ffmpeg: " + (err[-1] if err else "strumien zakonczony"))
        except Exception as e:
            set_err(gen, f"{type(e).__name__}: {e}")
        finally:
            if p and p.poll() is None: p.kill()
        for _ in range(30):
            if not alive(gen): return
            time.sleep(0.1)


# ---------------------------------------------------------------- MQTT (status + sterowanie)
SERIAL_RE = re.compile(r"^[A-Za-z0-9]{8,24}$")
PR_KEYS = ("gcode_state", "mc_percent", "mc_remaining_time", "layer_num", "total_layer_num", "nozzle_temper", "nozzle_target_temper",
           "bed_temper", "bed_target_temper", "chamber_temper", "subtask_name", "gcode_file", "print_error", "spd_lvl", "wifi_signal", "stg_cur")
MQ = {"sock": None, "lock": threading.Lock()}


def _rl(n):
    out = b""
    while True:
        d, n = n % 128, n // 128
        out += bytes([d | (128 if n else 0)])
        if not n: return out


def _str(x): x = x.encode(); return struct.pack(">H", len(x)) + x


def _pkt(t, body): return bytes([t]) + _rl(len(body)) + body


def _read_pkt(s):
    def rd(n):
        b = b""
        while len(b) < n:
            d = s.recv(n - len(b))
            if not d: raise ConnectionError("broker zamknal polaczenie")
            b += d
        return b
    h = rd(1)[0]; n = 0; m = 1
    while True:
        c = rd(1)[0]; n += (c & 127) * m; m *= 128
        if not c & 128: break
        if m > 128 ** 4: raise ConnectionError("zly pakiet MQTT")
    return h, rd(n) if n else b""


def mq_publish(obj):
    with MQ["lock"]:
        s, sn = MQ["sock"], S["serial"]
        if not s: raise ApiError("Brak polaczenia MQTT z drukarka (status/sterowanie niedostepne)", 409)
        s.sendall(_pkt(0x30, _str(f"device/{sn}/request") + json.dumps(obj).encode()))


def worker_mqtt(gen, host, code, serial):
    topic = f"device/{serial}/report"
    while alive(gen):
        s = None
        try:
            with LOCK: S["mq"] = "laczenie"
            s = CTX.wrap_socket(socket.create_connection((host, 8883), timeout=8), server_hostname=host)
            s.settimeout(5)
            s.sendall(_pkt(0x10, _str("MQTT") + bytes([4, 0xC2]) + struct.pack(">H", 30) + _str("glamox-%08x" % random.getrandbits(32)) + _str("bblp") + _str(code)))
            h, b = _read_pkt(s)
            if h >> 4 != 2 or len(b) < 2 or b[1] != 0:
                raise ConnectionError("MQTT odrzucil polaczenie (zly kod dostepu?)" if len(b) > 1 and b[1] in (4, 5) else "MQTT: brak CONNACK")
            s.sendall(_pkt(0x82, struct.pack(">H", 1) + _str(topic) + b"\0"))
            with MQ["lock"]: MQ["sock"] = s
            with LOCK: S["mq"] = "polaczony"
            mq_publish({"pushing": {"sequence_id": "1", "command": "pushall"}})
            last, ping = time.time(), time.time()
            while alive(gen):
                try: h, b = _read_pkt(s); last = time.time()
                except socket.timeout:
                    if time.time() - last > 90: raise ConnectionError("brak danych z drukarki")
                    h, b = 0, b""
                if time.time() - ping > 20: s.sendall(b"\xc0\x00"); ping = time.time()
                if h >> 4 == 3 and len(b) > 2:
                    tl = struct.unpack(">H", b[:2])[0]; p = b[2 + tl:]
                    if (h >> 1) & 3: p = p[2:]
                    try: pr = json.loads(p).get("print")
                    except ValueError: continue
                    if isinstance(pr, dict):
                        with LOCK:
                            if S["gen"] == gen:
                                for k in PR_KEYS:
                                    if k in pr: S["pr"][k] = pr[k]
                                if "hms" in pr: S["pr"]["hms"] = len(pr["hms"]) if isinstance(pr["hms"], list) else 0
                                for l in pr.get("lights_report") or []:
                                    if l.get("node") == "chamber_light": S["pr"]["light"] = l.get("mode")
        except Exception as e:
            with LOCK:
                if S["gen"] == gen: S["mq"] = f"blad: {type(e).__name__}: {e}"
        finally:
            with MQ["lock"]: MQ["sock"] = None
            if s:
                try: s.close()
                except OSError: pass
        for _ in range(50):
            if not alive(gen): return
            time.sleep(0.1)


CMDS = {"pause": {"print": {"sequence_id": "2", "command": "pause"}},
        "resume": {"print": {"sequence_id": "2", "command": "resume"}},
        "stop": {"print": {"sequence_id": "2", "command": "stop"}},
        "light_on": {"system": {"sequence_id": "2", "command": "ledctrl", "led_node": "chamber_light", "led_mode": "on", "led_on_time": 500, "led_off_time": 500, "loop_times": 0, "interval_time": 0}},
        "light_off": {"system": {"sequence_id": "2", "command": "ledctrl", "led_node": "chamber_light", "led_mode": "off", "led_on_time": 500, "led_off_time": 500, "loop_times": 0, "interval_time": 0}}}


def command(b):
    c = b.get("cmd")
    if c not in CMDS: raise ApiError("Nieznane polecenie")
    if c in ("pause", "stop") and b.get("confirm") is not True: raise ApiError("Wymagane potwierdzenie")
    st = S["pr"].get("gcode_state")
    if c == "pause" and st != "RUNNING": raise ApiError("Pauza mozliwa tylko w trakcie druku")
    if c == "resume" and st != "PAUSE": raise ApiError("Wznowienie mozliwe tylko po pauzie")
    if c == "stop" and st not in ("RUNNING", "PAUSE"): raise ApiError("Brak aktywnego druku do zatrzymania")
    mq_publish(CMDS[c])
    return {"ok": True}


def bambu_serials():
    """Numery seryjne drukarek znane Bambu Studio (tylko klucze - kody dostepu nie sa czytane)."""
    try:
        with open(os.path.expanduser("~/.config/BambuStudio/BambuStudio.conf")) as f: d = json.load(f)
        return [k for k in (d.get("access_code") or {}) if SERIAL_RE.match(k)]
    except Exception:
        return []


def bambu_code(serial):
    """Kod dostepu zapisany przez Bambu Studio dla tego numeru seryjnego (czytany tylko po stronie serwera, do przegladarki nie trafia)."""
    try:
        with open(os.path.expanduser("~/.config/BambuStudio/BambuStudio.conf")) as f: d = json.load(f)
        for key in ("access_code", "user_access_code"):
            c = (d.get(key) or {}).get(serial)
            if isinstance(c, str) and CODE_RE.match(c): return c
    except Exception:
        pass
    return ""


def discover(wait=6.0):
    """Nasluchuje rozgloszen SSDP drukarek Bambu w sieci lokalnej (tylko odbior, nic nie jest wysylane)."""
    found = {}
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    except (AttributeError, OSError): pass
    try:
        s.bind(("", 2021))
        try: ifs = [x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
        except OSError: ifs = []
        for ifip in set(ifs + ["0.0.0.0"]):
            try: s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton("239.255.255.250") + socket.inet_aton(ifip))
            except OSError: pass
        s.settimeout(1); t = time.time()
        while time.time() - t < wait:
            try: data, addr = s.recvfrom(4096)
            except socket.timeout: continue
            kv = {}
            for l in data.decode("utf-8", "replace").splitlines():
                if ":" in l: k, v = l.split(":", 1); kv[k.strip()] = v.strip()
            if "DevModel.bambu.com" in kv or "DevName.bambu.com" in kv:
                found[addr[0]] = {"ip": addr[0], "name": kv.get("DevName.bambu.com", ""), "model": kv.get("DevModel.bambu.com", ""), "serial": kv.get("USN", "")}
    except OSError:
        pass
    finally: s.close()
    return {"printers": list(found.values())}


def checks(host, mode):
    c, p1, x1 = [], tcp_open(host, 6000), tcp_open(host, 322)
    c.append({"ok": bool(p1 or x1), "title": f"Drukarka odpowiada ({host})" if (p1 or x1) else f"Brak odpowiedzi z {host}",
              "fix": "" if (p1 or x1) else "Sprawdz adres IP (ekran drukarki: Ustawienia > WLAN) oraz czy komputer jest w tej samej sieci."})
    if mode == "auto": mode = "p1" if p1 else ("x1" if x1 else "p1")
    if mode == "p1": c.append({"ok": p1, "title": "Port kamery 6000 (P1 / A1)", "fix": "" if p1 else "Wlacz tryb LAN w drukarce; modele X1 uzywaja portu 322 - wybierz tryb X1."})
    else:
        c.append({"ok": x1, "title": "Port kamery 322 (X1 / RTSPS)", "fix": "" if x1 else "Na ekranie drukarki wlacz tryb LAN oraz Podglad na zywo (LAN Mode Liveview)."})
        ff = bool(shutil.which("ffmpeg"))
        c.append({"ok": ff, "title": "ffmpeg zainstalowany", "fix": "" if ff else "sudo apt install ffmpeg"})
    return c, mode


def connect(b):
    host, code, mode = (b.get("host") or "").strip(), (b.get("code") or "").strip(), b.get("mode") or "auto"
    if not code and S["code"] and S["host"] == host: code = S["code"]
    from_bambu = False
    if not code and SERIAL_RE.match((b.get("serial") or "").strip()):
        code = bambu_code((b.get("serial") or "").strip()); from_bambu = bool(code)
    if not HOST_RE.match(host): raise ApiError("Podaj adres IP drukarki")
    if not CODE_RE.match(code): raise ApiError("Kod dostepu: 4-16 znakow alfanumerycznych (ekran drukarki: Ustawienia > WLAN)")
    if mode not in ("auto", "p1", "x1"): mode = "auto"
    serial = (b.get("serial") or "").strip()
    if serial and not SERIAL_RE.match(serial): raise ApiError("Numer seryjny: 8-24 znaki alfanumeryczne (Bambu Studio / ekran drukarki: Ustawienia > Urzadzenie)")
    ch, m = checks(host, mode)
    if not ch[0]["ok"] or not all(x["ok"] for x in ch[1:]): return {"checks": ch, "started": False}
    with LOCK:
        S.update(host=host, code=code, mode=mode, proto=m, serial=serial, status="laczenie", err="", frame=None, n=0, t=0.0, fps=0.0, w=0, h=0, pr={}, mq="wylaczony" if not serial else "laczenie")
        S["gen"] += 1; gen = S["gen"]
    threading.Thread(target=worker_p1 if m == "p1" else worker_x1, args=(gen, host, code), daemon=True).start()
    if serial: threading.Thread(target=worker_mqtt, args=(gen, host, code, serial), daemon=True).start()
    cfg0 = {"host": host, "mode": mode, "serial": serial}
    if b.get("remember") and not from_bambu: srvbase.save_cfg("printcam", {**cfg0, "code": code}); os.chmod(os.path.join(srvbase.DATA, "printcam.json"), 0o600)
    else: srvbase.save_cfg("printcam", cfg0)
    return {"checks": ch, "started": True, "proto": m}


def disconnect():
    with LOCK: S["gen"] += 1; S.update(status="rozlaczony", frame=None, err="", mq="wylaczony", pr={})
    return {"ok": True}


def snapshot():
    with LOCK: jpg = S["frame"]
    if not jpg: raise ApiError("Brak obrazu do zapisania")
    d = os.path.expanduser("~/Pictures"); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, time.strftime("drukarka-%Y%m%d-%H%M%S.jpg"))
    with open(p, "wb") as f: f.write(jpg)
    return {"path": p}


def cam_get(path, q, _b):
    if path == "/api/cam/state":
        cfg = srvbase.load_cfg("printcam")
        with LOCK:
            return {"status": S["status"], "err": S["err"], "host": S["host"], "proto": S["proto"], "fps": round(S["fps"], 1), "w": S["w"], "h": S["h"],
                    "age": round(time.time() - S["t"], 1) if S["t"] else None, "ffmpeg": bool(shutil.which("ffmpeg")),
                    "mq": S["mq"], "pr": dict(S["pr"]), "serials": bambu_serials(),
                    "cfg": {"host": cfg.get("host", ""), "mode": cfg.get("mode", "auto"), "serial": cfg.get("serial", ""), "saved_code": bool(cfg.get("code"))}}
    if path == "/api/cam/frame":
        with LOCK: jpg, n = S["frame"], S["n"]
        if not jpg: return (204, "text/plain", b"")
        if q.get("n") == str(n): return (304, "text/plain", b"")
        return (200, "image/jpeg", jpg, {"X-N": n})
    return None


def cam_post(path, q, b):
    if path == "/api/cam/discover": return discover()
    if path == "/api/cam/connect": return connect(b)
    if path == "/api/cam/disconnect": return disconnect()
    if path == "/api/cam/snapshot": return snapshot()
    if path == "/api/cam/cmd": return command(b)
    return None


def cam_init():
    cfg = srvbase.load_cfg("printcam")
    if cfg.get("code") and cfg.get("host"): S.update(host=cfg["host"], code=cfg["code"])
