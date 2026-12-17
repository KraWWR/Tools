#!/usr/bin/env python3
"""Flashowanie + Procedura produkcyjna VX3 / VX4 w jednej aplikacji z przelacznikiem trybu (FLASH / PROD).

Logika zostaje w flash_server.py i production_server.py; ta warstwa kieruje /api/flash/* i /api/prod/* do wlasciwego modulu
oraz udostepnia biblioteke plikow OS (domyslnie ~/Vertex-OS): obrazy .img/.img.xz do flashowania i aktualizacje .swu.
"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS); sys.path.insert(0, os.path.join(TOOLS, "flash")); sys.path.insert(0, os.path.join(TOOLS, "production"))
import srvbase  # noqa: E402
from srvbase import ApiError  # noqa: E402
import flash_server as F  # noqa: E402
import production_server as P  # noqa: E402

DEFAULT_LIB = os.path.join(os.path.expanduser("~"), "Vertex-OS")


def lib_dir():
    return os.path.realpath(os.path.expanduser(srvbase.load_cfg("flashprod").get("lib") or DEFAULT_LIB))


def library():
    root = lib_dir(); items = []
    if os.path.isdir(root):
        for dp, dn, fn in os.walk(root):
            dn[:] = sorted(d for d in dn if not d.startswith("."))
            for n in sorted(fn):
                low = n.lower()
                kind = "img" if low.endswith((".img", ".img.xz")) else "swu" if low.endswith(".swu") else None
                if not kind: continue
                p = os.path.join(dp, n); rel = os.path.relpath(p, root)
                board = "VX4" if "VX4" in rel.upper().split(os.sep)[:2] or "OS4" in n.upper() else "VX3" if "VX3" in rel.upper().split(os.sep)[:2] or "YOUNGTEEN" in n.upper() else ""
                items.append({"path": p, "rel": rel, "name": n, "kind": kind, "board": board, "size": os.path.getsize(p), "mtime": int(os.path.getmtime(p))})
    return {"dir": root, "exists": os.path.isdir(root), "items": items}


def reveal(path):
    p = os.path.realpath(os.path.expanduser(path or ""))
    if not (p == lib_dir() or p.startswith(lib_dir() + os.sep) or os.path.isdir(p)): raise ApiError("Niedozwolona sciezka")
    d = p if os.path.isdir(p) else os.path.dirname(p)
    subprocess.Popen(["xdg-open", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True}


def get(path, q, b):
    if path == "/api/lib": return library()
    if path == "/api/mode": return {"mode": srvbase.load_cfg("flashprod").get("mode", "flash")}
    if path.startswith("/api/flash/"): return F.get("/api/" + path[len("/api/flash/"):], q, b)
    if path.startswith("/api/prod/"): return P.get("/api/" + path[len("/api/prod/"):], q, b)
    raise ApiError("not found", 404)


def post(path, q, b):
    if path == "/api/mode":
        c = srvbase.load_cfg("flashprod"); c["mode"] = "prod" if b.get("mode") == "prod" else "flash"; srvbase.save_cfg("flashprod", c); return {"ok": True}
    if path == "/api/lib/dir":
        d = os.path.realpath(os.path.expanduser(b.get("dir", "")))
        if not os.path.isdir(d): raise ApiError("To nie jest folder")
        c = srvbase.load_cfg("flashprod"); c["lib"] = d; srvbase.save_cfg("flashprod", c); return library()
    if path == "/api/reveal": return reveal(b.get("path"))
    if path.startswith("/api/flash/"): return F.post("/api/" + path[len("/api/flash/"):], q, b)
    if path.startswith("/api/prod/"): return P.post("/api/" + path[len("/api/prod/"):], q, b)
    raise ApiError("not found", 404)


def main():
    srvbase.run("Flash / Produkcja", os.path.join(HERE, "index.html"), get, post, "krawwr-flashprod", 8773, "1240,860", on_exit=P.stop)


if __name__ == "__main__":
    main()
