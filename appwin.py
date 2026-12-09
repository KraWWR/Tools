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
        for n in ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "brave-browser",
                  "chromium", "chromium-browser"):
            w = shutil.which(n)
            if w:
                cands.append(w)
        cands.append(os.path.join(HOME, "opt/chrome/opt/google/chrome/chrome"))
    for c in cands:
        if c and os.path.isfile(c) and "/snap/" not in os.path.realpath(c) and "/snap/" not in c:
            return c
    return None


def open_window(url, name, size="1440,920", wm_class=None):
    """Otwiera okno aplikacji bez paska adresu; osobny profil na narzedzie (~/.glamox-tools/profiles/<name>)."""
    exe = find_browser()
    if exe:
        prof = os.path.join(DATA, "profiles", name)
        os.makedirs(prof, exist_ok=True)
        args = [exe, f"--app={url}", f"--user-data-dir={prof}", f"--window-size={size}",
                "--no-first-run", "--no-default-browser-check", "--disable-features=Translate,MediaRouter"]
        if wm_class:
            args.append(f"--class={wm_class}")
        try:
            return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as ex:
            print("Nie udalo sie otworzyc okna aplikacji:", ex, file=sys.stderr)
    webbrowser.open(url)
    return None


def notify(title, msg):
    try:
        subprocess.Popen(["notify-send", title, msg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        print(f"{title}: {msg}")
