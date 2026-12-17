"""Wspolne: otwieranie okna aplikacji (Chromium --app) dla narzedzi KraWWR Tools."""
import os, shutil, subprocess, sys, webbrowser

HOME = os.path.expanduser("~")
DATA = os.path.join(HOME, ".glamox-tools")


def find_browser():
    """Chrome/Edge/Brave/Chromium z obsluga trybu --app. Wersje snap pomijamy (izolacja, brak dostepu do profilu)."""
    cands = []
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if base:
                cands += [os.path.join(base, r) for r in (r"Microsoft\Edge\Application\msedge.exe",
                          r"Google\Chrome\Application\chrome.exe", r"BraveSoftware\Brave-Browser\Application\brave.exe")]
    else:
        # Chrome/Brave przed Edge: Edge na tym komputerze sam loguje konto firmowe i wyswietla okno synchronizacji
        cands.append(os.path.join(HOME, "opt/chrome/opt/google/chrome/chrome"))
        for n in ("google-chrome", "google-chrome-stable", "brave-browser", "chromium", "chromium-browser",
                  "microsoft-edge", "microsoft-edge-stable"):
            w = shutil.which(n)
            if w:
                cands.append(w)
    for c in cands:
        if c and os.path.isfile(c) and "/snap/" not in os.path.realpath(c) and "/snap/" not in c:
            return c
    return None


def open_window(url, name, size="1440,920", wm_class=None):
    """Otwiera okno aplikacji bez paska adresu; osobny profil na narzedzie (~/.glamox-tools/profiles/<name>)."""
    exe = find_browser()
    if exe:
        # osobny profil dla kazdej przegladarki: profil zalozony przez Edge nie miesza sie z Chrome (bledy tokenow, polityk, rozszerzen)
        b = os.path.basename(os.path.realpath(exe))
        prof = os.path.join(DATA, "profiles", name if "msedge" in b or "edge" in b else f"{name}-{b}")
        os.makedirs(prof, exist_ok=True)
        args = [exe, f"--app={url}", f"--user-data-dir={prof}", f"--window-size={size}",
                "--no-first-run", "--disable-translate", "--no-default-browser-check",
                "--disable-sync", "--disable-signin-promo", "--disable-background-networking", "--disable-component-update",
                "--disable-features=Translate,TranslateUI,TranslateRPCs,MediaRouter,msImplicitSignin,msEdgeSyncConsent,SigninInterceptBubbleV2,PasswordManagerOnboarding",
                "--password-store=basic", "--disable-hang-monitor", "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows", "--disable-background-timer-throttling"]
        if wm_class:
            args.append(f"--class={wm_class}")
        args.append("--disable-background-mode")
        try:
            pr = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            if wm_class and shutil.which("xdotool"): _watch_window(args, prof, wm_class)
            return pr
        except OSError as ex:
            print("Nie udalo sie otworzyc okna aplikacji:", ex, file=sys.stderr)
    webbrowser.open(url)
    return None


def _watch_window(args, prof, wm_class):
    """Chrome z tym samym profilem, ktory juz dziala (zawieszony / bez okna), przejmuje nowe zadanie i nic nie pokazuje.
    Jesli po ~8 s nie ma okna danej klasy: konczymy procesy tego profilu i uruchamiamy okno jeszcze raz."""
    import threading, time
    def has_window():
        r = subprocess.run(["xdotool", "search", "--class", wm_class], capture_output=True, text=True)
        return bool(r.stdout.split())
    def tag():
        # jawne powiazanie okna ze skrotem (.desktop) w GNOME: _GTK_APPLICATION_ID = id wpisu; dock pokazuje wtedy okno jako uruchomiona aplikacje
        if not shutil.which("xprop"): return
        for wid in subprocess.run(["xdotool", "search", "--class", wm_class], capture_output=True, text=True).stdout.split():
            subprocess.run(["xprop", "-id", wid, "-f", "_GTK_APPLICATION_ID", "8u", "-set", "_GTK_APPLICATION_ID", wm_class], capture_output=True)
    def go():
        for _ in range(16):
            time.sleep(0.5)
            if has_window(): time.sleep(0.8); tag(); return
        subprocess.run(["pkill", "-f", "--", f"--user-data-dir={prof}"], capture_output=True)
        time.sleep(1.5)
        try: subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError: pass
    threading.Thread(target=go, daemon=False).start()


def notify(title, msg):
    try:
        subprocess.Popen(["notify-send", title, msg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        print(f"{title}: {msg}")


def hub_running():
    """Port dzialajacego huba albo 0."""
    import urllib.request
    for port in range(8760, 8765):
        try:
            if b"KraWWR Tools" in urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=0.7).read(4000): return port
        except Exception:
            continue
    return 0


def back_to_hub():
    """Pokazuje okno Tools: dziala i ma okno -> na wierzch (takze zminimalizowane); dziala, ale okno zamknieto -> otwiera nowe okno; nie dziala -> uruchamia hub."""
    here = os.path.dirname(os.path.abspath(__file__))
    port = hub_running()
    if port:
        # wmctrl -lx widzi tylko okna zarzadzane przez WM (xdotool search lapie tez niemapowane okna pomocnicze Chrome i wtedy
        # windowactivate nie przywraca zminimalizowanego okna); klasa okna Chrome --app to "<host>.krawwr-tools", np. "127.0.0.1.krawwr-tools"
        if shutil.which("wmctrl"):
            try:
                lst = subprocess.run(["wmctrl", "-lx"], capture_output=True, text=True, timeout=5).stdout.splitlines()
                ids = [l.split()[0] for l in lst if len(l.split()) > 2 and l.split()[2].endswith("krawwr-tools")]
                ok = False
                for wid in ids:
                    ok = subprocess.run(["wmctrl", "-i", "-a", wid], capture_output=True, timeout=5).returncode == 0 or ok
                if ok: return True
            except (OSError, subprocess.SubprocessError):
                pass
        if shutil.which("xdotool"):
            try:
                if subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "krawwr-tools", "windowactivate"], capture_output=True, timeout=5).returncode == 0: return True
            except (OSError, subprocess.SubprocessError):
                pass
        open_window(f"http://127.0.0.1:{port}/", "hub", "1100,760", wm_class="krawwr-tools")   # hub zyje, ale bez okna
        return True
    subprocess.Popen([sys.executable, os.path.join(here, "hub.py")], cwd=here, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return True
