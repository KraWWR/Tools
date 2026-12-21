#!/usr/bin/env python3
"""Druk 3D: katalog modeli (GitHub + reczne STL) -> uklad na stole -> projekt otwierany w Bambu Studio (drukarka jest obslugiwana tam).

Katalog:
  * wbudowana migawka: models/ w repozytorium (models.json + stl/),
  * synchronizacja z GitHubem (przycisk w oknie): git (SSH uzytkownika) + pliki LFS -> ~/.glamox-tools/models/,
  * modele dodane recznie: ~/.glamox-tools/models-manual/.
Historia: lokalna pamiec podreczna Bambu Studio + ~/.glamox-tools/print_history.json (tylko: nazwa, data, wynik, material, masa, czas, plyta).
"""
import glob, json, os, re, shutil, struct, subprocess, sys, threading, time, urllib.request, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import srvbase  # noqa: E402
import bambujob  # noqa: E402  (projekt .3mf z ukladu stolu -> Bambu Studio)
from srvbase import ApiError  # noqa: E402

DATA = srvbase.DATA
LIB = os.path.join(DATA, "models")             # po synchronizacji z GitHubem
MAN = os.path.join(DATA, "models-manual")      # dodane recznie
REPO = os.path.join(DATA, "lab-mechanics")     # lokalny klon
CFG = os.path.join(DATA, "print3d.json")
DEFAULT_REPO = "git@github.com:glamox-lms/lab-mechanics.git"


# Migawka modeli NIE jest czescia paczki (modele pochodza z prywatnego repozytorium) - katalog pobiera sie przyciskiem GitHub (SSH).
BUNDLED = os.path.join(HERE, "models")
VENDOR = os.path.join(HERE, "vendor")


def jread(p, default):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except Exception:
        return default


def jwrite(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def root_dir():
    return LIB if os.path.isfile(os.path.join(LIB, "models.json")) else BUNDLED


def load_models():
    out, sync = [], jread(os.path.join(DATA, "print3d_sync.json"), {})
    root = root_dir()
    for m in jread(os.path.join(root, "models.json"), []):
        m = dict(m); m["_dir"] = root; m["source"] = "github" if root == LIB else "migawka"; m["new"] = m["id"] in sync.get("added", []); out.append(m)
    ids = {m["id"] for m in out}
    for m in jread(os.path.join(MAN, "manual.json"), []):
        m = dict(m); m["_dir"] = MAN; m["source"] = "reczny"
        if m["id"] in ids: m["id"] = m["id"] + "-reczny"
        out.append(m)
    return out


# ---------- analiza STL i README
def stl_stats(path):
    d = open(path, "rb").read()
    if len(d) < 84: raise ApiError("To nie jest plik STL")
    n = struct.unpack_from("<I", d, 80)[0]
    if 84 + 50 * n != len(d): raise ApiError("Obslugiwany jest tylko binarny STL (ASCII wyeksportuj ponownie jako binarny)")
    vol = area = 0.0; mn = [1e18] * 3; mx = [-1e18] * 3
    for r in struct.iter_unpack("<12fH", d[84:]):
        ax, ay, az, bx, by, bz, cx, cy, cz = r[3:12]
        vol += (ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)) / 6
        ux, uy, uz, wx, wy, wz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
        area += 0.5 * ((uy * wz - uz * wy) ** 2 + (uz * wx - ux * wz) ** 2 + (ux * wy - uy * wx) ** 2) ** .5
        for v in (ax, bx, cx): mn[0] = min(mn[0], v); mx[0] = max(mx[0], v)
        for v in (ay, by, cy): mn[1] = min(mn[1], v); mx[1] = max(mx[1], v)
        for v in (az, bz, cz): mn[2] = min(mn[2], v); mx[2] = max(mx[2], v)
    return {"tris": n, "vol": round(abs(vol) / 1000, 3), "area": round(area / 100, 2), "bbox": [round(mx[k] - mn[k], 1) for k in range(3)]}


def slicer_settings(p):
    try:
        c = json.loads(zipfile.ZipFile(p).read("Metadata/project_settings.config"))
        g = lambda k: (c.get(k)[0] if isinstance(c.get(k), list) else c.get(k))
        return {k: g(k) for k in ["sparse_infill_density", "sparse_infill_pattern", "wall_loops", "top_shell_layers", "bottom_shell_layers", "layer_height", "filament_type", "nozzle_temperature", "enable_support"]}
    except Exception:
        return None


def parse_readme(path):
    t = open(path, encoding="utf-8", errors="replace").read()
    g = lambda k: (re.search(r"\|\s*" + k + r"[^|]*\|\s*([^|]+?)\s*\|", t) or [None, None])[1]
    tag = re.search(r"^>\s*(.+)$", t, re.M)
    bom = []
    if "## Hardware" in t:
        bom = [list(b) for b in re.findall(r"^\|\s*([\d–-]+)\s*\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|$", t.split("## Hardware")[1].split("##")[0], re.M) if not re.match(r"^-+$", b[1])]
    clean = lambda v: None if (v is None or "TODO" in v) else v
    return {"tagline": tag[1] if tag else "", "status": g("Status"), "category": g("Category"), "target": g("Target"),
            "readme": {"material": clean(g("Material")), "infill": clean(g("Infill")), "time": clean(g("Estimated print time")),
                       "weight": clean(g(r"Weight \(printed[^)]*\)")), "size": clean(g("Overall size[^|]*")), "supports": clean(g("Supports"))}, "bom": bom}


REC = {"mount-din-rail-base": ("PETG", "Zatrzaski DIN pracują na zginanie – w PLA pękają po kilku cyklach (tak samo ostrzega README)."),
       "mount-dali-simulator-6mm": ("PETG", "Wkrętki i wkładki gwintowane na gorąco – PETG lepiej znosi naprężenia i ciepło lutownicy."),
       "mount-dali2-pb-panel": ("PETG", "Wkładki gwintowane + wciskany panel: PETG jest mniej kruchy niż PLA."),
       "holder-tridonic-msensor-g3": ("PETG", "Wcisk czujników i wkładki M3 – PETG tolerancyjniejszy, kilka cykli wkładania."),
       "mount-tablet": ("PETG", "Podstawa pod tablet, obciążenie statyczne; PLA wystarczy, PETG daje zapas przy cieple z sąsiednich urządzeń."),
       "din-rail-profile": ("PLA", "Sztywny profil, tylko ściskanie, wcisk szyny – PLA daje najlepszą sztywność i wymiarowość (tak jak w README).")}
REC_DEF = ("PLA", "Element statyczny na szynie DIN bez zatrzasków – PLA wystarczy; PETG, jeśli ma stać blisko zasilaczy/sterowników (nagrzewanie).")
DIN_W = {"base": "~51 g (slicer)", "extension": "~50 g (slicer)", "distance": "~45 g (szacunek)"}


# ---------- synchronizacja z GitHubem
SYNC = {"state": "idle", "msg": "", "t": 0, "result": None}
SLOCK = threading.Lock()


def _set(**k):
    SYNC.update(k)


def lfs_fetch(repo_url, wants):
    """wants: lista (oid, size, dst). Pobiera obiekty LFS (SSH: git-lfs-authenticate). Bez instalowania git-lfs."""
    m = re.match(r"git@github\.com:(.+?)(?:\.git)?$", repo_url)
    if not m: raise ApiError("Synchronizacja obsluguje adres SSH git@github.com:wlasciciel/repo.git")
    auth = json.loads(subprocess.check_output(["ssh", "-o", "BatchMode=yes", "git@github.com", "git-lfs-authenticate", m[1], "download"], timeout=40))
    h = {**auth["header"], "Accept": "application/vnd.git-lfs+json", "Content-Type": "application/vnd.git-lfs+json"}
    body = json.dumps({"operation": "download", "transfers": ["basic"], "objects": [{"oid": o, "size": s} for o, s, _ in wants]}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request(auth["href"] + "/objects/batch", body, h), timeout=60))
    by = {o["oid"]: o for o in r["objects"]}
    for i, (oid, size, dst) in enumerate(wants):
        d = by[oid]
        if "error" in d: raise ApiError(f"LFS: {d['error'].get('message')}")
        a = d["actions"]["download"]
        data = urllib.request.urlopen(urllib.request.Request(a["href"], headers=a.get("header", {})), timeout=120).read()
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".tmp", "wb") as f: f.write(data)
        os.replace(dst + ".tmp", dst)
        _set(msg=f"Pobieram pliki: {i + 1}/{len(wants)}")


def pointer(path):
    try:
        t = open(path, "rb").read(300).decode("utf-8", "replace")
        m = re.search(r"oid sha256:(\w+)\nsize (\d+)", t)
        return (m[1], int(m[2])) if t.startswith("version https://git-lfs") and m else None
    except OSError:
        return None


def do_sync():
    try:
        url = jread(CFG, {}).get("repo", DEFAULT_REPO)
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -o BatchMode=yes")
        if os.path.isdir(os.path.join(REPO, ".git")):
            _set(msg="Pobieram zmiany z GitHuba…")
            subprocess.run(["git", "-C", REPO, "fetch", "--depth", "1", "origin"], check=True, env=env, capture_output=True, timeout=180)
            subprocess.run(["git", "-C", REPO, "reset", "--hard", "FETCH_HEAD"], check=True, env=env, capture_output=True, timeout=60)
        else:
            _set(msg="Klonuję repozytorium…")
            os.makedirs(DATA, exist_ok=True)
            subprocess.run(["git", "clone", "--depth", "1", url, REPO], check=True, env=env, capture_output=True, timeout=300)
        commit = subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        prev = {m["id"]: m for m in load_models() if m["source"] != "reczny"}
        oids = jread(os.path.join(LIB, "oids.json"), {})
        parts = [d for d in sorted(os.listdir(REPO)) if os.path.isfile(os.path.join(REPO, d, "README.md")) and d != "templates"]
        wants, plan = [], []
        for d in parts:
            for f in sorted(glob.glob(os.path.join(REPO, d, "*.stl"))):
                name = os.path.basename(f)[:-4]
                three = [c for c in [f[:-4] + ".3mf"] + sorted(glob.glob(os.path.join(REPO, d, "*.3mf"))) if os.path.isfile(c)]
                ptr = pointer(f); dst = os.path.join(LIB, "stl", name + ".stl")
                if ptr:
                    if oids.get(name) != ptr[0] or not os.path.isfile(dst): wants.append((ptr[0], ptr[1], dst))
                else:
                    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(f, dst); ptr = None
                p3 = None
                if three:
                    p3 = pointer(three[0]); d3 = os.path.join(LIB, "3mf", name + ".3mf")
                    if p3:
                        if oids.get(name + ".3mf") != p3[0] or not os.path.isfile(d3): wants.append((p3[0], p3[1], d3))
                    else:
                        os.makedirs(os.path.dirname(d3), exist_ok=True); shutil.copyfile(three[0], d3)
                plan.append((d, name, f, ptr, p3))
        if wants:
            _set(msg=f"Pobieram pliki: 0/{len(wants)}")
            lfs_fetch(url, wants)
        _set(msg="Analizuję modele…")
        models, newoids = [], {}
        for d, name, f, ptr, p3 in plan:
            rd = parse_readme(os.path.join(REPO, d, "README.md"))
            st = stl_stats(os.path.join(LIB, "stl", name + ".stl"))
            rec = REC.get(d, REC_DEF); variant = name[len(d):].strip("-") or "główny"
            m = {"id": name, "part": d, **rd, "variant": variant, **{k: st[k] for k in ("vol", "area", "bbox", "tris")},
                 "slicer": slicer_settings(os.path.join(LIB, "3mf", name + ".3mf")) if p3 is not None or os.path.isfile(os.path.join(LIB, "3mf", name + ".3mf")) else None,
                 "rec": {"material": rec[0], "why": rec[1]}, "file": f"stl/{name}.stl"}
            if d == "din-rail-profile":
                m["readme"].update(material="PLA (Bambu PLA Basic)", infill="30 % rectilinear", weight=DIN_W.get(variant), size=None, time="~1 h 12 min / szt.")
            models.append(m)
            if ptr: newoids[name] = ptr[0]
            if p3: newoids[name + ".3mf"] = p3[0]
        jwrite(os.path.join(LIB, "oids.json"), {**oids, **newoids})
        added = [m["id"] for m in models if m["id"] not in prev]
        removed = [i for i in prev if i not in {m["id"] for m in models}]
        jwrite(os.path.join(LIB, "models.json"), models)
        res = {"time": time.strftime("%Y-%m-%d %H:%M"), "commit": commit, "added": added, "removed": removed, "count": len(models), "downloaded": len(wants)}
        jwrite(os.path.join(DATA, "print3d_sync.json"), res)
        _set(state="done", msg="", result=res)
    except subprocess.CalledProcessError as e:
        _set(state="error", msg="git: " + ((e.stderr or b"").decode("utf-8", "replace").strip()[-300:] or str(e)))
    except ApiError as e:
        _set(state="error", msg=str(e))
    except Exception as e:
        _set(state="error", msg=f"{type(e).__name__}: {e}")


# ---------- historia druku
def _hits(o):
    if isinstance(o, dict):
        if isinstance(o.get("hits"), list): return o["hits"]
        for v in o.values():
            r = _hits(v)
            if r: return r
    return None


def history():
    home = os.path.expanduser("~")
    seen, out = set(), []
    for pat in (os.path.join(home, ".cache/bambu-studio/WebKitCache/*/Blobs/*"), os.path.join(home, ".var/app/com.bambulab.BambuStudio/cache/bambu-studio/WebKitCache/*/Blobs/*")):
        for f in glob.glob(pat):
            try:
                if not 5000 < os.path.getsize(f) < 8_000_000: continue
                raw = open(f, "rb").read()
                if not raw.lstrip().startswith(b"{") or b'"hits"' not in raw: continue
                hits = _hits(json.loads(raw.decode("utf-8", "replace")))
            except Exception:
                continue
            for h in hits or []:
                try:
                    key = h.get("id") or (h.get("title"), h.get("startTime"))
                    if key in seen or "title" not in h or "costTime" not in h: continue
                    seen.add(key)
                    ams = h.get("amsDetailMapping") or []
                    out.append({"title": h["title"], "start": (h.get("startTime") or "")[:16].replace("T", " "), "ok": h.get("status") == 2,
                                "g": round(float(h.get("weight") or 0), 2), "min": round((h.get("costTime") or 0) / 60),
                                "mat": ",".join(sorted({a.get("filamentType") for a in ams if a.get("filamentType")})) or "?",
                                "bed": h.get("bedType") or "", "dev": h.get("deviceName") or h.get("deviceModel") or "", "src": "Bambu"})
                except Exception:
                    continue
    for r in jread(os.path.join(DATA, "print_history.json"), []): out.append(dict(r, src="app"))
    out.sort(key=lambda r: r["start"], reverse=True)
    return out


def add_manual(b):
    src = os.path.realpath(os.path.expanduser(b.get("path", "")))
    if not os.path.isfile(src) or not src.lower().endswith(".stl"): raise ApiError("Wskaż plik .stl")
    name = re.sub(r"[^a-z0-9]+", "-", (b.get("name") or os.path.basename(src)[:-4]).lower()).strip("-")[:40] or "model"
    st = stl_stats(src)
    man = jread(os.path.join(MAN, "manual.json"), [])
    if any(m["id"] == name for m in man): raise ApiError("Model o tej nazwie już istnieje (zmień nazwę)")
    os.makedirs(os.path.join(MAN, "stl"), exist_ok=True); shutil.copyfile(src, os.path.join(MAN, "stl", name + ".stl"))
    mat = b.get("material") if b.get("material") in ("PLA", "PETG", "ABS", "ASA") else "PLA"
    man.append({"id": name, "part": name, "tagline": (b.get("tagline") or "Model dodany ręcznie").strip()[:200], "status": "ręczny", "category": b.get("category") or "inne", "target": "",
                "readme": {"material": mat, "infill": (str(b.get("infill")) + " %") if b.get("infill") else None, "time": None, "weight": None, "size": None, "supports": None},
                "bom": [], "variant": "główny", **st, "slicer": None, "rec": {"material": mat, "why": "Materiał wybrany przy dodawaniu modelu."}, "file": f"stl/{name}.stl"})
    jwrite(os.path.join(MAN, "manual.json"), man)
    return {"ok": True, "id": name}


def del_manual(b):
    man = jread(os.path.join(MAN, "manual.json"), []); keep = [m for m in man if m["id"] != b.get("id")]
    if len(keep) == len(man): raise ApiError("To nie jest model dodany ręcznie", 404)
    jwrite(os.path.join(MAN, "manual.json"), keep)
    try: os.remove(os.path.join(MAN, "stl", b["id"] + ".stl"))
    except OSError: pass
    return {"ok": True}


def get(path, q, body):
    if path == "/api/models": return [{k: v for k, v in m.items() if k != "_dir"} for m in load_models()]
    if path == "/api/history": return history()
    if path == "/api/sync/status": return {**SYNC, "last": jread(os.path.join(DATA, "print3d_sync.json"), None), "repo": jread(CFG, {}).get("repo", DEFAULT_REPO)}
    if path == "/api/stl":
        m = next((x for x in load_models() if x["id"] == q.get("id")), None)
        if not m: raise ApiError("nie ma takiego modelu", 404)
        return (200, "application/octet-stream", open(os.path.join(m["_dir"], m["file"]), "rb").read())
    raise ApiError("nie ma", 404)


def export_stl(b):
    """Kopiuje plik STL modelu do ~/Downloads (nie nadpisuje istniejacych: dopisuje _2, _3...)."""
    m = next((x for x in load_models() if x["id"] == b.get("id")), None)
    if not m: raise ApiError("nie ma takiego modelu", 404)
    src = os.path.join(m["_dir"], m["file"]); dl = os.path.join(os.path.expanduser("~"), "Downloads"); os.makedirs(dl, exist_ok=True)
    base, ext = os.path.splitext(re.sub(r"[^A-Za-z0-9._ -]", "_", m["id"]) + ".stl"); dst, k = os.path.join(dl, base + ext), 1
    while os.path.exists(dst): k += 1; dst = os.path.join(dl, f"{base}_{k}{ext}")
    shutil.copyfile(src, dst)
    return {"ok": True, "path": dst, "size": os.path.getsize(dst)}


def reveal_dir(b):
    d = os.path.realpath(os.path.expanduser(b.get("path") or ""))
    dl = os.path.realpath(os.path.join(os.path.expanduser("~"), "Downloads"))
    if os.path.dirname(d) != dl and d != dl: raise ApiError("niedozwolona sciezka")
    subprocess.Popen(["xdg-open", dl], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True}


def open_github(b):
    url = jread(CFG, {}).get("repo", DEFAULT_REPO)
    m = re.match(r"git@github\.com:(.+?)(?:\.git)?$", url) or re.match(r"https://github\.com/(.+?)(?:\.git)?/?$", url)
    if not m: raise ApiError("nieznany adres repozytorium")
    web = "https://github.com/" + m[1]
    subprocess.Popen(["xdg-open", web], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True, "url": web}


JOBS = os.path.join(DATA, "print3d-jobs")


def open_bambu(b):
    """Sklada projekt .3mf jednej plyty (czesci, pozycje, profil) i otwiera go w Bambu Studio."""
    models = {m["id"]: m for m in load_models()}
    parts, first = [], None
    for it in b.get("items", []):
        m = models.get(it.get("id"))
        mm = it.get("m")
        if not m or not isinstance(mm, list) or len(mm) != 16 or not all(isinstance(x, (int, float)) for x in mm): raise ApiError("zly uklad czesci")
        if first is None: first = m
        parts.append({"name": m["id"], "stl": os.path.join(m["_dir"], m["file"]), "m": [float(x) for x in mm], "px": float(it.get("px", 0)), "py": float(it.get("py", 0))})
    if not parts: raise ApiError("pusta plyta")
    S = b.get("settings") or {}
    proj = None
    for m in (models[i["id"]] for i in b["items"] if i.get("id") in models):
        proj = bambujob.source_project(m["_dir"], m["id"])
        if proj: break
    if proj: proj = bambujob.patch_settings(proj, S, bool(b.get("supOn")))
    os.makedirs(JOBS, exist_ok=True)
    old = sorted(glob.glob(os.path.join(JOBS, "*.3mf")), key=os.path.getmtime)
    for f in old[:-19]:
        try: os.remove(f)
        except OSError: pass
    n = int(b.get("plate", 1))
    out = os.path.join(JOBS, f"{time.strftime('%Y%m%d-%H%M%S')}_plyta{n}_{bambujob.safe_name(parts[0]['name'])}.3mf")
    try: tris = bambujob.build(parts, S, out, proj, f"płyta {n}")
    except (OSError, ValueError) as e: raise ApiError("nie udalo sie zlozyc projektu: " + str(e))
    opened = bambujob.open_in_bambu(out)
    return {"ok": True, "path": out, "tris": tris, "opened": opened, "profile": bool(proj),
            "message": "Projekt otwarty w Bambu Studio." if opened else "Nie znaleziono Bambu Studio – projekt zapisany, otwórz go ręcznie."}


def post(path, q, body):
    if path == "/api/github": return open_github(body)
    if path == "/api/export": return export_stl(body)
    if path == "/api/reveal": return reveal_dir(body)
    if path == "/api/bambu": return open_bambu(body)
    if path == "/api/sync":
        with SLOCK:
            if SYNC["state"] == "running": return {"started": False}
            _set(state="running", msg="Start…", t=time.time(), result=None)
        threading.Thread(target=do_sync, daemon=True).start()
        return {"started": True}
    if path == "/api/add": return add_manual(body)
    if path == "/api/delete": return del_manual(body)
    raise ApiError("nie ma", 404)


def main():
    srvbase.run("Druk 3D", os.path.join(HERE, "index.html"), get, post, "krawwr-print3d", 8774, "1480,900",
                static={"/vendor/three.module.min.js": os.path.join(VENDOR, "three.module.min.js"),
                        "/vendor/STLLoader.js": os.path.join(VENDOR, "STLLoader.js"),
                        "/vendor/OrbitControls.js": os.path.join(VENDOR, "OrbitControls.js")})


if __name__ == "__main__":
    main()
