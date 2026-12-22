"""Aktualizacja paczki KraWWR Tools ze strony (downloads/version.json): sprawdzenie wersji, pobranie, sha256, podmiana z kopia zapasowa.

Uzywane przez hub i narzedzia. Dziala tylko w pelnej paczce (obok jest ten plik), nie w kopii deweloperskiej (.git).
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # korzen paczki (tools/..)
PY = sys.executable

# ---- aktualizacja: porownanie z downloads/version.json na stronie, pobranie paczki, weryfikacja sha256, podmiana plikow ----
BASE = os.environ.get("KRAWWR_BASE") or "https://krawwr.github.io/Tools/downloads/"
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


HUB_PATHS = ["hub.py", "appwin.py", "hub", "start.sh", "install.sh", "README.md", "wheels",
             "tools/updater.py", "tools/srvbase.py", "tools/appapi.py", "tools/appmenu.js", "tools/changelog.json"]   # hub importuje te pliki; historia zmian idzie z Tools
SHARED = ["tools/srvbase.py", "tools/shared.css", "tools/shared.js"]
TOOL_IDS = ("dali", "battery", "tablet", "flashprod", "bambu", "print3d")
EXTRA_DIRS = {"flashprod": ["tools/flash", "tools/production"]}  # moduly uzywane przez narzedzie obok jego wlasnego katalogu


def comp_paths(c):
    """Pliki nalezace do skladnika: 'hub' albo id narzedzia. Narzedzia na srvbase biora tez pliki wspolne."""
    if c == "hub": return list(HUB_PATHS)
    if c not in TOOL_IDS: raise ValueError("nieznany skladnik: " + str(c))
    return ["tools/" + c] + EXTRA_DIRS.get(c, []) + ["appwin.py", "tools/updater.py", "tools/appapi.py", "tools/appmenu.js", "tools/i18n.js", "tools/srvbase.py"] + [x for x in SHARED if x != "tools/srvbase.py"]


def _walk(root, rel):
    p = os.path.join(root, rel)
    if os.path.isfile(p): yield p, rel; return
    for d, ds, fs in os.walk(p):
        ds[:] = [x for x in ds if x not in ("__pycache__", "logs")]
        for f in fs:
            if not f.endswith((".pyc", ".log")):
                fp = os.path.join(d, f); yield fp, os.path.relpath(fp, root).replace(os.sep, "/")


def comp_hash(root, c):
    h = hashlib.sha256()
    for fp, arc in sorted((x for r in comp_paths(c) for x in _walk(root, r)), key=lambda x: x[1]):
        h.update(arc.encode() + b"\0" + open(fp, "rb").read() + b"\0")
    return h.hexdigest()[:10]


def supported():
    return os.path.isfile(os.path.join(HERE, "hub.py")) and not os.path.isdir(os.path.join(HERE, ".git"))


def update_check(component=None):
    info = json.loads(_get(BASE + "version.json", 100000))
    if not re.fullmatch(r"[0-9a-f]{6,64}", str(info.get("version", ""))) or not re.fullmatch(r"[A-Za-z0-9._-]+\.zip", str(info.get("file", ""))):
        raise RuntimeError("niepoprawny version.json")
    cur = local_version()
    avail = info["version"] != cur
    if component:  # tylko gdy zmienily sie pliki tego skladnika (hash liczony z plikow na dysku i porownywany z version.json)
        want = (info.get("components") or {}).get(component)
        cur = comp_hash(HERE, component); avail = bool(want) and want != cur
        info = {**info, "version_c": want}
    return {"current": cur, "latest": (info.get("version_c") if component else info["version"]), "built": info.get("built", ""), "available": avail,
            "dev": os.path.isdir(os.path.join(HERE, ".git")), "info": info}


def update_status():
    """Stan wszystkich skladnikow naraz (jedno pobranie version.json): 'hub' (zakladka Tools) i kazde narzedzie osobno."""
    dev = os.path.isdir(os.path.join(HERE, ".git"))
    info = json.loads(_get(BASE + "version.json", 100000))
    if not re.fullmatch(r"[0-9a-f]{6,64}", str(info.get("version", ""))): raise RuntimeError("niepoprawny version.json")
    comps = {}
    for c in ("hub",) + TOOL_IDS:
        want = (info.get("components") or {}).get(c); have = comp_hash(HERE, c)
        comps[c] = {"available": (not dev) and bool(want) and want != have, "current": have, "latest": want}
    return {"dev": dev, "current": local_version(), "latest": info["version"], "components": comps,
            "count": sum(1 for v in comps.values() if v["available"])}


def api_status():
    if not supported(): return {"unsupported": True, "components": {}, "count": 0}
    try: return update_status()
    except Exception as ex: return {"error": f"Nie mozna sprawdzic: {ex}", "components": {}, "count": 0, "current": local_version()}


def update_apply(component=None, target=None):
    """target = wpis z releases.json ({version,file,sha256,size}) -> instalacja WSKAZANEJ (np. starszej) wersji calej paczki."""
    if target:
        if not re.fullmatch(r"[0-9a-f]{6,64}", str(target.get("version", ""))) or not re.fullmatch(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?\.zip", str(target.get("file", ""))) or ".." in target["file"]:
            raise RuntimeError("niepoprawny wpis wersji")
        c = {"dev": os.path.isdir(os.path.join(HERE, ".git")), "available": target["version"] != local_version(), "info": target}
        component = None
    else:
        c = update_check(component)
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
        if component and comp_hash(new, component) != info["components"][component]: raise RuntimeError("Skladnik w paczce nie zgadza sie z version.json")
        if open(os.path.join(new, "VERSION")).read().split()[0] != info["version"]: raise RuntimeError("Wersja w paczce nie zgadza sie z version.json")
        r = subprocess.run([PY, "-m", "py_compile", os.path.join(new, "hub.py")], capture_output=True)
        if r.returncode: raise RuntimeError("Nowy hub.py nie przechodzi kontroli skladni")
        shutil.rmtree(backup, ignore_errors=True); os.makedirs(backup)
        moved = []
        try:
            for it in (comp_paths(component) if component else SWAP):
                src = os.path.join(new, it)
                if not os.path.exists(src): continue
                cur = os.path.join(HERE, it)
                if os.path.exists(cur): os.makedirs(os.path.dirname(os.path.join(backup, it)), exist_ok=True); os.replace(cur, os.path.join(backup, it)); moved.append((it, True))
                else: moved.append((it, False))
                os.makedirs(os.path.dirname(cur), exist_ok=True); os.replace(src, cur)
        except Exception:
            for it, had in reversed(moved):  # cofniecie
                cur = os.path.join(HERE, it); shutil.rmtree(cur, ignore_errors=True) if os.path.isdir(cur) else (os.path.exists(cur) and os.remove(cur))
                if had: os.replace(os.path.join(backup, it), cur)
            raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return {"ok": True, "updated": True, "version": info["version"], "component": component}


def api_check(component=None):
    """Dla narzedzi: bezpieczna odpowiedz JSON (bez wyjatkow)."""
    if not supported(): return {"unsupported": True}
    try:
        c = update_check(component); c.pop("info", None); return c
    except Exception as ex:
        return {"error": f"Nie mozna sprawdzic: {ex}", "current": local_version()}


def api_apply(component=None, target=None):
    """Podmienia pliki paczki, ale NIE restartuje narzedzia (nie przerywamy trwajacego pomiaru) - uzytkownik zamyka i otwiera narzedzie."""
    if not supported(): raise RuntimeError("Aktualizacja niedostepna w tej kopii")
    if UPD["busy"]: raise RuntimeError("Aktualizacja juz trwa")
    UPD["busy"] = True
    try: return update_apply(component, target)
    finally: UPD["busy"] = False
