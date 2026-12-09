#!/usr/bin/env python3
"""Battery Tool - lokalny serwer: obsluguje porty szeregowe (pyserial) i serwuje interfejs (index.html).

Uruchomienie:  python battery_server.py   (otworzy przegladarke pod http://127.0.0.1:8765)
Wymaga tylko pyserial. Dziala w kazdej przegladarce (takze Firefox), bo port czyta Python, nie przegladarka.
Serwer slucha WYLACZNIE na 127.0.0.1 i wymaga losowego tokenu (ochrona przed obcymi stronami).
"""
import argparse, json, os, secrets, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    sys.exit("Brak modulu pyserial. Zainstaluj:  python -m pip install pyserial")

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = secrets.token_urlsafe(24)
PORTS = {}          # id -> {"ser":Serial,"lock":Lock,"name":str}
PORTS_LOCK = threading.Lock()
NEXT_ID = [1]


def list_ports():
    out = []
    for p in sorted(serial.tools.list_ports.comports(), key=lambda x: x.device):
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


ROUTES = {"/api/open": api_open, "/api/send": api_send, "/api/query": api_query, "/api/close": api_close}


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
        elif path == "/api/ports":
            if self.headers.get("X-Token") != TOKEN: return self._json(403, {"error": "token"})
            self._json(200, {"ports": list_ports()})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Token") != TOKEN:
            return self._json(403, {"error": "token"})
        fn = ROUTES.get(self.path)
        if not fn: return self._json(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            self._json(200, fn(json.loads(self.rfile.read(n) or b"{}")))
        except Exception as ex:
            self._json(500, {"error": f"{type(ex).__name__}: {ex}"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    srv = None
    for p in range(a.port, a.port + 20):
        try: srv = ThreadingHTTPServer(("127.0.0.1", p), H); break
        except OSError: continue
    if not srv: sys.exit("Nie znaleziono wolnego portu.")
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Battery Tool dziala: {url}\nZamknij to okno (albo Ctrl+C), zeby zakonczyc.")
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        for e in list(PORTS.values()):
            try: e["ser"].close()
            except Exception: pass


if __name__ == "__main__":
    main()
