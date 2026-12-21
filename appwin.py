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


def open_window(url, name, size="1440,920", wm_class=None, icon=None):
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
            if wm_class and shutil.which("xdotool"): _watch_window(args, prof, wm_class, icon)
            return pr
        except OSError as ex:
            print("Nie udalo sie otworzyc okna aplikacji:", ex, file=sys.stderr)
    webbrowser.open(url)
    return None


def ensure_launcher(wm_class, name, comment, icon_svg, launch_py):
    """Pulpit (GNOME dock) pokazuje ikone tylko dla aplikacji z wpisem .desktop; okno bez wpisu dostaje ogolna zebatke.
    Gdy aplikacja uruchomiona z Tools nie ma jeszcze swojego skrotu, tworzymy go (tylko nowe pliki uzytkownika, istniejacych nie ruszamy:
    zmiana przypietego skrotu potrafi wywrocic gnome-shell). StartupWMClass = klasa okna; wpis laczy okno z ikona."""
    try:
        home = os.path.expanduser("~")
        apps = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "applications")
        desk = os.path.join(apps, wm_class + ".desktop")
        if os.path.exists(desk) or not os.path.isfile(icon_svg) or not os.path.isfile(launch_py): return False
        icons = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "icons", "hicolor", "scalable", "apps")
        os.makedirs(apps, exist_ok=True); os.makedirs(icons, exist_ok=True)
        shutil.copyfile(icon_svg, os.path.join(icons, wm_class + ".svg"))
        with open(desk, "w") as f:
            f.write("[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec=python3 \"%s\"\nIcon=%s\nTerminal=false\nCategories=Utility;Electronics;\nStartupWMClass=%s\n"
                    % (name, comment, launch_py, wm_class, wm_class))
        for tool in (["gtk-update-icon-cache", "-f", "-t", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(icons))), "icons", "hicolor")],):
            if shutil.which(tool[0]): subprocess.run(tool, capture_output=True, timeout=20)
        return True
    except Exception:
        return False


def _icon_cardinals(svg, size=64):
    """icon.svg -> lista liczb dla _NET_WM_ICON (szer, wys, piksele ARGB); None, gdy brak ImageMagick."""
    if not svg or not os.path.isfile(svg) or not shutil.which("convert"): return None
    try:
        raw = subprocess.run(["convert", "-background", "none", "-density", "300", svg, "-resize", f"{size}x{size}", "-depth", "8", "rgba:-"],
                             capture_output=True, timeout=15).stdout
    except Exception:
        return None
    if len(raw) != size * size * 4: return None
    return [size, size] + [(raw[i + 3] << 24) | (raw[i] << 16) | (raw[i + 1] << 8) | raw[i + 2] for i in range(0, len(raw), 4)]


def _x11_set_icon(wids, cardinals):
    import ctypes, ctypes.util
    lib = ctypes.util.find_library("X11")
    if not lib or not wids: return
    try:
        x = ctypes.CDLL(lib)
        x.XOpenDisplay.restype = ctypes.c_void_p; x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XInternAtom.restype = ctypes.c_ulong; x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        x.XFlush.argtypes = [ctypes.c_void_p]; x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        d = x.XOpenDisplay(None)
        if not d: return
        prop = x.XInternAtom(d, b"_NET_WM_ICON", 0)
        data = (ctypes.c_ulong * len(cardinals))(*cardinals)   # format 32 = tablica C long
        for w in wids: x.XChangeProperty(d, w, prop, 6, 32, 0, data, len(cardinals))   # XA_CARDINAL=6, PropModeReplace=0
        x.XFlush(d); x.XCloseDisplay(d)
    except Exception:
        pass


def _watch_window(args, prof, wm_class, icon=None):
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
    def set_icon():
        # ikona okna na pasku takze bez zainstalowanego skrotu (.desktop): Chrome w trybie app nie uzywa SVG z favicon.
        # xprop ucina liste do 64 elementow, wiec zapis idzie wprost przez libX11 (ctypes)
        c = _icon_cardinals(icon)
        if not c: return
        wids = subprocess.run(["xdotool", "search", "--class", wm_class], capture_output=True, text=True).stdout.split()
        _x11_set_icon([int(w) for w in wids], c)
    def go():
        for _ in range(16):
            time.sleep(0.5)
            if has_window():
                time.sleep(0.8); tag()
                for _ in range(10): set_icon(); time.sleep(2)   # Chrome nadpisuje ikone po zaladowaniu favicon
                return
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
