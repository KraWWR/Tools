#!/usr/bin/env python3
"""Flashowanie VX3 / VX4 (Raspberry Pi CM) przez USB: wybor obrazu .img/.img.xz, rpiboot, zapis na eMMC.

rpiboot jest w paczce (tools/flash/usbboot). Wymaga na komputerze: libusb-1.0, pkexec lub sudo, xz (dla .img.xz). Obrazow nie dostarczamy - wskazuje je uzytkownik.
Zapis idzie wylacznie na urzadzenie USB 0a5c:0104 (CM4 w trybie mass-storage), nigdy na inny dysk.
"""
import glob, os, re, shutil, subprocess, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import srvbase  # noqa: E402
from srvbase import ApiError  # noqa: E402

HELPER = os.path.join(HERE, "flash_helper.sh")
HOME = os.path.expanduser("~")
JOB = {"state": "idle", "log": [], "step": "", "pct": None, "proc": None, "img": "", "board": ""}
LOCK = threading.Lock()


def rd(p):
    try:
        with open(p) as f: return f.read().strip()
    except OSError: return ""


def usb_state():
    """none | boot (CM w trybie rpiboot) | msd (mass-storage, gotowy do zapisu)."""
    st = "none"
    for d in glob.glob("/sys/bus/usb/devices/*"):
        if rd(d + "/idVendor") != "0a5c": continue
        pid = rd(d + "/idProduct")
        if pid == "0104": return "msd"
        if pid in ("2764", "2711", "2763"): st = "boot"
    return st


def find_tool():
    cands = [os.environ.get("RPIBOOT_DIR", ""), os.path.join(HERE, "usbboot"), os.path.join(HOME, "usbboot"), "/opt/usbboot", "/usr/local/share/usbboot", "/usr/share/rpiboot"]
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "rpiboot")) and os.path.isdir(os.path.join(c, "mass-storage-gadget64")):
            return os.path.join(c, "rpiboot"), os.path.join(c, "mass-storage-gadget64")
    w = shutil.which("rpiboot")
    for g in ("/usr/share/rpiboot/mass-storage-gadget64", "/usr/share/rpiboot/mass-storage-gadget"):
        if w and os.path.isdir(g): return w, g
    return None, None


def missing_libs(rp):
    """Biblioteki wspoldzielone, ktorych brakuje rpiboot (np. libusb) -> podpowiedz apt."""
    try:
        out = subprocess.run(["ldd", rp], capture_output=True, text=True).stdout
    except OSError:
        return []
    return [l.split("=>")[0].strip() for l in out.splitlines() if "not found" in l]


def img_total(path):
    if path.lower().endswith(".xz"):
        out = subprocess.run(["xz", "--robot", "--list", path], capture_output=True, text=True).stdout
        for l in out.splitlines():
            if l.startswith("totals"): return int(l.split("\t")[4])
        raise ApiError("Nie mozna odczytac rozmiaru z .xz")
    return os.path.getsize(path)


def state(_q=None):
    rp, g = find_tool()
    with LOCK:
        job = {k: JOB[k] for k in ("state", "step", "pct", "img", "board")}
        job["log"] = len(JOB["log"])
    ml = missing_libs(rp) if rp else []
    return {"usb": usb_state(), "rpiboot": rp, "missing_libs": ml, "elevate": "pkexec" if shutil.which("pkexec") else ("sudo" if shutil.which("sudo") else None),
            "xz": bool(shutil.which("xz")), "job": job, "cfg": srvbase.load_cfg("flash")}


def reader(proc, total):
    buf = b""
    while True:
        c = proc.stdout.read(1)
        if not c: break
        if c in (b"\n", b"\r"):
            line = buf.decode(errors="replace").strip(); buf = b""
            if not line: continue
            with LOCK:
                m = re.match(r"^(\d+) bytes", line)
                if line.startswith("STEP "): JOB["step"] = line[5:]
                elif m and total: JOB["pct"] = min(100, int(m.group(1)) * 100 // total)
                if m:
                    if JOB["log"] and JOB["log"][-1].startswith("»dd"): JOB["log"][-1] = "»dd " + line
                    else: JOB["log"].append("»dd " + line)
                else: JOB["log"].append(line)
        else: buf += c
    rc = proc.wait()
    with LOCK:
        ok = rc == 0 and any(l == "DONE" for l in JOB["log"])
        JOB["state"] = "done" if ok else "error"
        JOB["proc"] = None
        if ok: JOB["pct"] = 100


def start(d):
    img = d.get("img", "")
    if not os.path.isfile(img) or not img.lower().endswith((".img", ".img.xz")): raise ApiError("Wybierz plik obrazu .img lub .img.xz")
    if d.get("board") not in ("VX3", "VX4"): raise ApiError("Wybierz plytke VX3 lub VX4")
    rp, g = find_tool()
    if not rp: raise ApiError("Nie znaleziono rpiboot (powinien byc w paczce, folder tools/flash/usbboot).")
    ml = missing_libs(rp)
    if ml: raise ApiError("Brakuje bibliotek systemowych: " + ", ".join(ml) + ". Na Ubuntu: sudo apt install libusb-1.0-0 libcap2")
    if img.lower().endswith(".xz") and not shutil.which("xz"): raise ApiError("Brak programu xz")
    total = img_total(img)
    if total < 100_000_000: raise ApiError("Plik jest za maly na obraz systemu")
    el = ["pkexec"] if shutil.which("pkexec") else (["sudo", "-n"] if shutil.which("sudo") else None)
    if not el: raise ApiError("Brak pkexec/sudo")
    with LOCK:
        if JOB["state"] == "running": raise ApiError("Flashowanie juz trwa")
        JOB.update(state="running", log=[], step="start", pct=0, img=img, board=d["board"])
    srvbase.save_cfg("flash", {"dir": os.path.dirname(img), "board": d["board"]})
    proc = subprocess.Popen(el + ["/bin/bash", HELPER, img, rp, g, str(total)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    JOB["proc"] = proc
    threading.Thread(target=reader, args=(proc, total), daemon=True).start()
    return {"ok": True}


def cancel():
    with LOCK: p = JOB["proc"]
    if p: raise ApiError("Przerwanie w trakcie zapisu zostawiloby uszkodzony system - poczekaj na koniec albo odlacz zasilanie CM4.")
    return {"ok": True}


def get(path, q, _b):
    if path == "/api/state": return state()
    if path == "/api/log":
        n = int(q.get("since", 0))
        with LOCK: return {"lines": JOB["log"][n:], "n": len(JOB["log"]), **{k: JOB[k] for k in ("state", "step", "pct")}}
    if path == "/api/inspect":
        p = q.get("img", "")
        if not os.path.isfile(p): raise ApiError("Brak pliku")
        return {"size": os.path.getsize(p), "total": img_total(p)}
    raise ApiError("not found", 404)


def post(path, q, b):
    if path == "/api/flash": return start(b)
    if path == "/api/cancel": return cancel()
    raise ApiError("not found", 404)


def main():
    srvbase.run("Flashowanie", os.path.join(HERE, "index.html"), get, post, "krawwr-flash", 8771, "1100,760")


if __name__ == "__main__":
    main()
