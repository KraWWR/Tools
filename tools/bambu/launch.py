#!/usr/bin/env python3
"""Uruchamia Bambu Studio (zewnetrzna aplikacja Bambu Lab). Szuka: $BAMBU_STUDIO, AppImage w ~/Applications/BambuStudio, PATH, Flatpak."""
import glob, os, shutil, subprocess, sys


def find():
    env = os.environ.get("BAMBU_STUDIO")
    if env and os.access(env, os.X_OK): return [env]
    home = os.path.expanduser("~")
    for pat in (home + "/Applications/BambuStudio/*.AppImage", home + "/Applications/Bambu*.AppImage", home + "/Downloads/Bambu*Studio*.AppImage"):
        for p in sorted(glob.glob(pat), reverse=True):
            if os.access(p, os.X_OK): return [p]
    for n in ("bambu-studio", "BambuStudio"):
        p = shutil.which(n)
        if p: return [p]
    if shutil.which("flatpak") and subprocess.run(["flatpak", "info", "com.bambulab.BambuStudio"], capture_output=True).returncode == 0:
        return ["flatpak", "run", "com.bambulab.BambuStudio"]
    return None


def main():
    cmd = find()
    if not cmd:
        msg = "Nie znaleziono Bambu Studio.\nPobierz AppImage: https://github.com/bambulab/BambuStudio/releases\nZapisz w ~/Applications/BambuStudio/ i nadaj prawo wykonania (lub ustaw BAMBU_STUDIO)."
        print(msg, file=sys.stderr)
        if shutil.which("zenity"): subprocess.run(["zenity", "--error", "--no-markup", "--title=Bambu Studio", "--text=" + msg])
        sys.exit(1)
    os.execv(cmd[0] if cmd[0].startswith("/") else shutil.which(cmd[0]), cmd + sys.argv[1:])


if __name__ == "__main__":
    main()
