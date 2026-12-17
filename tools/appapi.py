"""Wspolne API ustawien aplikacji (dla srvbase, DALI, Battery i huba): wyglad, wersje, potwierdzenie „sprawdzone”, powrot do starszej wersji.

Rejestr wersji: <BASE>/releases.json (budowany przez build_zips.py, zawiera kilka ostatnich wydan z archiwalnymi paczkami).
Potwierdzenia: issue „Wersja <ver>” w GitHub Issues repozytorium KraWWR/Tools; reakcja 👍 = „sprawdzone, dziala”.
GitHub pilnuje, by jedna osoba zaglosowala raz. Zapis wymaga osobistego tokenu uzytkownika (Issues: read/write) zapisanego w ~/.glamox-tools/github.json (0600);
odczyt licznikow dziala bez tokenu. Token nie jest nigdzie zwracany ani logowany i jest wysylany wylacznie do api.github.com.
"""
import json, os, re, stat, threading, time, urllib.error, urllib.request
import updater

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.expanduser("~"), ".glamox-tools")
REPO = os.environ.get("KRAWWR_REPO") or "KraWWR/Tools"
GH = os.environ.get("KRAWWR_GH_API") or "https://api.github.com"
KEEP = 3           # ile starszych, potwierdzonych wersji pokazujemy do powrotu
CACHE = {"t": 0, "v": None}
LOCK = threading.Lock()


class AppError(Exception):
    def __init__(self, msg, code=400): super().__init__(msg); self.code = code


def _tok_path(): return os.path.join(DATA, "github.json")


def _token():
    try: return json.load(open(_tok_path())).get("token") or ""
    except Exception: return ""


def _gh(method, path, body=None, auth=False):
    h = {"User-Agent": "krawwr-tools", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if auth:
        t = _token()
        if not t: raise AppError("Brak tokenu GitHub – wklej go w Ustawieniach.", 401)
        h["Authorization"] = "Bearer " + t
    req = urllib.request.Request(GH + path, method=method, headers=h, data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=15) as r: return r.status, json.loads(r.read(2_000_000) or b"null")
    except urllib.error.HTTPError as e:
        msg = {401: "Token GitHub odrzucony (nieważny lub bez uprawnień Issues: read/write).", 403: "GitHub odmówił (limit zapytań albo brak uprawnień tokenu).",
               404: "Nie znaleziono repozytorium " + REPO + " (token musi mieć do niego dostęp)."}.get(e.code, f"GitHub: HTTP {e.code}")
        raise AppError(msg, 502 if e.code >= 500 else e.code if e.code in (401, 403, 404) else 502)
    except (urllib.error.URLError, OSError) as e:
        raise AppError(f"Brak połączenia z GitHub: {getattr(e, 'reason', e)}", 502)


def _title(ver): return "Wersja " + ver


def _counts():
    """{wersja: {n, issue}} z GitHub Issues (odczyt anonimowy lub z tokenem, jesli jest)."""
    out, page = {}, 1
    while page <= 3:
        _, items = _gh("GET", f"/repos/{REPO}/issues?state=all&per_page=100&page={page}", auth=bool(_token()))
        for it in items or []:
            if "pull_request" in it: continue
            m = re.fullmatch(r"Wersja ([0-9a-f]{6,64})", it.get("title", ""))
            if m: out[m.group(1)] = {"n": (it.get("reactions") or {}).get("+1", 0), "issue": it["number"]}
        if len(items or []) < 100: break
        page += 1
    return out


def _releases():
    info = json.loads(updater._get(updater.BASE + "releases.json", 300000))
    rel = info.get("releases") if isinstance(info, dict) else None
    if not isinstance(rel, list): raise AppError("Niepoprawny releases.json", 502)
    ok = []
    for r in rel:
        if re.fullmatch(r"[0-9a-f]{6,64}", str(r.get("version", ""))) and re.fullmatch(r"[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)?\.zip", str(r.get("file", ""))) and ".." not in r["file"] \
           and isinstance(r.get("size"), int) and re.fullmatch(r"[0-9a-f]{64}", str(r.get("sha256", ""))):
            ok.append({k: r.get(k, "") for k in ("version", "file", "sha256", "size", "built")})
    return ok


def versions(force=False):
    cur = updater.local_version()
    with LOCK:
        if not force and CACHE["v"] and time.time() - CACHE["t"] < 60 and CACHE["v"]["current"] == cur: return CACHE["v"]
    res = {"current": cur, "supported": updater.supported(), "token": bool(_token()), "repo": REPO, "releases": [], "errors": []}
    try: rel = _releases()
    except AppError as e: rel = []; res["errors"].append(str(e))
    except Exception as e: rel = []; res["errors"].append(f"Nie można pobrać listy wersji: {e}")
    try: cnt = _counts()
    except AppError as e: cnt = {}; res["errors"].append(str(e))
    for r in rel:
        c = cnt.get(r["version"], {})
        r["confirmed"] = c.get("n", 0); r["current"] = r["version"] == cur
    res["releases"] = rel
    res["current_confirmed"] = cnt.get(cur, {}).get("n", 0) if cur != "dev" else 0
    # powrot: starsze od biezacej wersje potwierdzone przez >=1 osobe, najwyzej KEEP (releases.json jest od najnowszej)
    idx = next((i for i, r in enumerate(rel) if r["current"]), None)
    older = rel[idx + 1:] if idx is not None else [r for r in rel]
    res["rollback"] = [r["version"] for r in older if r["confirmed"] >= 1][:KEEP]
    with LOCK: CACHE.update(t=time.time(), v=res)
    return res


def confirm():
    ver = updater.local_version()
    if not re.fullmatch(r"[0-9a-f]{6,64}", ver): raise AppError("To kopia deweloperska – brak numeru wersji do potwierdzenia.")
    cnt = _counts(); c = cnt.get(ver)
    if not c:
        built = next((r.get("built", "") for r in _safe_releases() if r["version"] == ver), "")
        _, it = _gh("POST", f"/repos/{REPO}/issues", {"title": _title(ver), "body": f"Potwierdzenia „sprawdzone, działa” dla wersji **{ver}** KraWWR Tools" + (f" (zbudowana {built})" if built else "") +
                    ".\n\nReakcja 👍 pod tym wpisem = potwierdzam, że ta wersja działa. Wpisu nie zamykać ani nie edytować."}, auth=True)
        num = it["number"]
    else: num = c["issue"]
    code, _ = _gh("POST", f"/repos/{REPO}/issues/{num}/reactions", {"content": "+1"}, auth=True)
    v = versions(force=True)
    return {"ok": True, "already": code == 200, "version": ver, "confirmed": v["current_confirmed"]}


def _safe_releases():
    try: return _releases()
    except Exception: return []


def rollback(ver):
    v = versions(force=True)
    if ver not in v["rollback"]: raise AppError("Ta wersja nie jest na liście potwierdzonych wersji do powrotu.")
    t = next(r for r in v["releases"] if r["version"] == ver)
    try: r = updater.api_apply(None, {k: t[k] for k in ("version", "file", "sha256", "size")})
    except RuntimeError as e: raise AppError(str(e), 409)
    with LOCK: CACHE["t"] = 0
    return r


def save_token(tok):
    tok = (tok or "").strip()
    os.makedirs(DATA, exist_ok=True)
    if not tok:
        try: os.remove(_tok_path())
        except OSError: pass
        return {"ok": True, "token": False}
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,255}", tok): raise AppError("To nie wygląda na token GitHub.")
    fd = os.open(_tok_path(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump({"token": tok}, f)
    os.chmod(_tok_path(), stat.S_IRUSR | stat.S_IWUSR)
    _, me = _gh("GET", "/user", auth=True)   # sprawdzenie tokenu
    return {"ok": True, "token": True, "login": me.get("login")}


def handle(method, path, q, body):
    """Zwraca (kod, obiekt) dla /api/app/*, albo None gdy to nie nasza sciezka."""
    if not path.startswith("/api/app/"): return None
    try:
        if method == "GET" and path == "/api/app/changelog": return 200, {"entries": json.load(open(os.path.join(HERE, "changelog.json"), encoding="utf-8"))}
        if method == "GET" and path == "/api/app/versions": return 200, versions(force=q.get("force") == "1")
        if method == "POST":
            if path == "/api/app/confirm": return 200, confirm()
            if path == "/api/app/rollback": return 200, rollback(str(body.get("version", "")))
            if path == "/api/app/token": return 200, save_token(body.get("token"))
        return 404, {"error": "not found"}
    except AppError as e: return e.code, {"error": str(e)}
    except Exception as e: return 500, {"error": f"{type(e).__name__}: {e}"}
