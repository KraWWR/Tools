#!/usr/bin/env python3
"""Procedura produkcyjna VX3 / VX4: uruchamia pakiet produkcyjny (test_vertex.py) wskazany przez uzytkownika
i pokazuje jego przebieg w oknie. Odpowiedzi 1/0/Enter wysyla sie przyciskami.

Pakiet (skrypty, plik .swu, srodowisko venv, dane dostepowe) NIE jest czescia tego narzedzia - uzytkownik wskazuje folder.
"""
import os, pty, re, signal, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import srvbase  # noqa: E402
from srvbase import ApiError  # noqa: E402

RUN = {"proc": None, "fd": None, "buf": bytearray(), "state": "idle", "dir": "", "rc": None, "t0": 0}
LOCK = threading.Lock()


def inspect(d):
    d = os.path.realpath(os.path.expanduser(d or ""))
    if not os.path.isfile(os.path.join(d, "test_vertex.py")): raise ApiError("W tym folderze nie ma test_vertex.py - wskaz folder pakietu produkcyjnego")
    src = open(os.path.join(d, "test_vertex.py"), errors="replace").read()
    g = lambda pat: (re.search(pat, src, re.M) or [None, None])[1]
    swu = g(r'^UPDATE_NAME\s*=\s*[\'"]([^\'"]+)')
    py = os.path.join(d, "venv", "bin", "python")
    board = "VX4" if "vx4" in d.lower() or "vertex4" in d.lower() else ("VX3" if "vx3" in d.lower() or "vertex3" in d.lower() else "")
    return {"dir": d, "board": board, "proc_version": g(r'^PROC_VERSION\s*=\s*[\'"]([^\'"]+)'), "swu": swu,
            "swu_ok": bool(swu) and os.path.isfile(os.path.join(d, swu)), "swu_size": os.path.getsize(os.path.join(d, swu)) if swu and os.path.isfile(os.path.join(d, swu)) else 0,
            "venv": os.path.isfile(py), "ssh_ip": g(r"^SSH_IP\s*=\s*[\'\"]([^\'\"]+)"),
            "printers": [x for x in (g(r"^PRINTER_QR_IP\s*=\s*[\'\"]([^\'\"]+)"), g(r"^PRINTER_MAC_IP\s*=\s*[\'\"]([^\'\"]+)")) if x]}


def pump(fd, proc):
    while True:
        try: data = os.read(fd, 4096)
        except OSError: break
        if not data: break
        with LOCK: RUN["buf"].extend(data)
    rc = proc.wait()
    with LOCK:
        RUN.update(state="done" if rc == 0 else "error", rc=rc, proc=None)
        RUN["buf"].extend(f"\n[proces zakonczony, kod {rc}]\n".encode())
    try: os.close(fd)
    except OSError: pass


def start(d):
    info = inspect(d.get("dir"))
    with LOCK:
        if RUN["state"] == "running": raise ApiError("Procedura juz trwa")
    if not info["swu_ok"]: raise ApiError(f"Brak pliku aktualizacji {info['swu']} w folderze pakietu")
    py = os.path.join(info["dir"], "venv", "bin", "python") if info["venv"] else sys.executable
    env = dict(os.environ, PYTHONPATH=info["dir"], PYTHONHTTPSVERIFY="0", PYTHONUNBUFFERED="1", TERM="dumb")
    m, s = pty.openpty()
    proc = subprocess.Popen([py, "-u", "test_vertex.py"], cwd=info["dir"], env=env, stdin=s, stdout=s, stderr=s, start_new_session=True, close_fds=True)
    os.close(s)
    with LOCK: RUN.update(proc=proc, fd=m, buf=bytearray(), state="running", dir=info["dir"], rc=None, t0=time.time())
    srvbase.save_cfg("production", {"dir": info["dir"]})
    threading.Thread(target=pump, args=(m, proc), daemon=True).start()
    return {"ok": True}


def stop():
    with LOCK: p = RUN["proc"]
    if p:
        try: os.killpg(p.pid, signal.SIGTERM)
        except OSError: pass
        threading.Timer(4, lambda: p.poll() is None and os.killpg(p.pid, signal.SIGKILL)).start()
    return {"ok": True}


def get(path, q, _b):
    if path == "/api/state":
        with LOCK: return {"state": RUN["state"], "dir": RUN["dir"], "elapsed": int(time.time() - RUN["t0"]) if RUN["state"] == "running" else 0, "cfg": srvbase.load_cfg("production")}
    if path == "/api/inspect": return inspect(q.get("dir"))
    if path == "/api/log":
        n = int(q.get("since", 0))
        with LOCK:
            chunk = bytes(RUN["buf"][n:]); tot = len(RUN["buf"])
        return {"text": chunk.decode(errors="replace"), "n": tot, "state": RUN["state"]}
    raise ApiError("not found", 404)


def post(path, q, b):
    if path == "/api/start": return start(b)
    if path == "/api/stop": return stop()
    if path == "/api/send":
        with LOCK:
            fd = RUN["fd"] if RUN["state"] == "running" else None
        if fd is None: raise ApiError("Procedura nie dziala")
        txt = str(b.get("text", ""))[:200]
        os.write(fd, (txt + "\n").encode()); return {"ok": True}
    raise ApiError("not found", 404)


def main():
    srvbase.run("Procedura produkcyjna", os.path.join(HERE, "index.html"), get, post, "krawwr-production", 8772, "1200,820", on_exit=stop)


if __name__ == "__main__":
    main()
