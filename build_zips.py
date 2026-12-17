#!/usr/bin/env python3
"""Buduje osobne paczki do pobrania (downloads/*.zip): kazde narzedzie samodzielnie + pelna paczka z menu Tools."""
import hashlib, json, os, time, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "downloads")

START_DALI = """#!/bin/sh
# DALI Tool (Linux). Wymaga python3 i Chrome/Edge/Brave (okno aplikacji).
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec python3 tools/dali/launch.py "$@"
"""
START_BATTERY = """#!/bin/sh
# Pomiar baterii (Linux). Wymaga python3 i Chrome/Edge/Brave; pyserial instaluje sie sam (offline, z wheels/).
cd "$(dirname "$(readlink -f "$0")")" || exit 1
V="$HOME/.glamox-tools/venv"
if ! "$V/bin/python" -c "import serial" 2>/dev/null; then
  python3 -m venv "$V" && "$V/bin/pip" install -q --no-index --find-links wheels pyserial || "$V/bin/pip" install -q pyserial || exit 1
fi
exec "$V/bin/python" tools/battery/launch.py "$@"
"""
README_DALI = """# DALI Tool (Linux)

Monitor magistrali DALI i sterowanie, w tym oprawy awaryjne. Interfejs: Lunatone DALI USB.

1. Rozpakuj, w terminalu w tym folderze: ./start.sh
2. Jednorazowo regula udev (dostep do interfejsu bez roota):
   sudo cp tools/dali/99-lunatone-dali.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger
   i podlacz interfejs ponownie.
3. Zamkniecie okna konczy program. Test bez sprzetu: ./start.sh --sim

Instalacja jako aplikacja (wpis w menu + ikona, do przypiecia do paska): ./install.sh   (usuniecie: ./install.sh --uninstall)
"""
README_BATTERY = """# Pomiar baterii (Linux)

Ladowanie/rozladowanie akumulatora z dwoch multimetrow (SCPI): napiecie, prad, pojemnosc, energia, wykresy, CSV.

1. Rozpakuj, w terminalu w tym folderze: ./start.sh  (pierwszy raz doinstaluje pyserial z wheels/)
2. Jeden miernik ustaw na V DC, drugi na A DC; w oknie kliknij "Podlacz" przy kazdym.
3. Zamkniecie okna konczy program.

Instalacja jako aplikacja (wpis w menu + ikona, do przypiecia do paska): ./install.sh   (usuniecie: ./install.sh --uninstall)
"""


START_FLASHPROD = """#!/bin/sh
# Flash / Produkcja VX3/VX4 (Linux). Wymaga python3, Chrome/Edge/Brave, pkexec lub sudo. Przelacznik FLASH / PROD w oknie.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec python3 tools/flashprod/launch.py "$@"
"""
START_FLASH = """#!/bin/sh
# Flashowanie VX3/VX4 (Linux). Wymaga python3, Chrome/Edge/Brave, rpiboot (~/usbboot), pkexec lub sudo.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec python3 tools/flash/launch.py "$@"
"""
START_PROD = """#!/bin/sh
# Procedura produkcyjna VX3/VX4 (Linux). Wymaga python3 i Chrome/Edge/Brave; pakiet produkcyjny wskazujesz w oknie.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec python3 tools/production/launch.py "$@"
"""
README_FLASHPROD = """# Flash / Produkcja VX3 / VX4 (Linux)

Jedna aplikacja z przelacznikiem FLASH / PROD: zapis obrazu na eMMC modulu CM przez USB (rpiboot) albo procedura produkcyjna (test_vertex.py).
Obrazow ani pakietu produkcyjnego nie dolaczamy - wskazujesz je w oknie (domyslna biblioteka plikow: ~/Vertex-OS).
Wymagania: python3, Chrome/Edge/Brave (opcjonalnie), libusb-1.0, pkexec (lub sudo), xz (dla .img.xz).
\n1. Rozpakuj, w terminalu w tym folderze: ./start.sh\n2. Instalacja jako aplikacja: ./install.sh\n"""
README_FLASH = """# Flashowanie VX3 / VX4 (Linux)

Zapis obrazu systemu na eMMC modulu CM przez USB (rpiboot). Obrazow nie dolaczamy - wskazujesz plik .img lub .img.xz.

rpiboot jest w paczce (tools/flash/usbboot, Apache 2.0). Wymagania: python3, Chrome/Edge/Brave (opcjonalnie), libusb-1.0, pkexec (lub sudo), xz (tylko dla .img.xz).
1. Rozpakuj, w terminalu w tym folderze: ./start.sh
2. Wybierz plytke i obraz, zaloz jumper EMMC_DISABLE, kabel w USB-OTG, podaj zasilanie.
3. Kliknij Flashuj (zapytanie o haslo administratora). Po zakonczeniu odlacz zasilanie i zdejmij jumper.
Zapis idzie wylacznie na urzadzenie USB 0a5c:0104 (CM w trybie mass-storage).

Instalacja jako aplikacja (wpis w menu + ikona, do przypiecia do paska): ./install.sh   (usuniecie: ./install.sh --uninstall)
"""
README_PROD = """# Procedura produkcyjna VX3 / VX4 (Linux)

Uruchamia pakiet produkcyjny (test_vertex.py) i pokazuje jego przebieg w oknie; odpowiedzi 1/0/Enter wysylasz przyciskami.
Pakietu (skrypty, plik .swu, venv) nie dolaczamy - wskazujesz folder w oknie.

1. Rozpakuj, w terminalu w tym folderze: ./start.sh
2. Wskaz folder pakietu produkcyjnego dla VX3 lub VX4, kliknij Start.
Komputer musi byc w sieci produkcyjnej (urzadzenie, drukarki etykiet).
Jesli pakiet nie ma dzialajacego venv, przy pierwszym starcie narzedzie samo zainstaluje moduly z requirement.txt (potrzebny internet, python3-venv).

Instalacja jako aplikacja (wpis w menu + ikona, do przypiecia do paska): ./install.sh   (usuniecie: ./install.sh --uninstall)
"""


START_TABLET = """#!/bin/sh
# Sterowanie tabletem (Linux). Wymaga python3, Chrome/Edge/Brave (opcjonalnie) i adb (sudo apt install adb) do dotyku i klawiszy.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
exec python3 tools/tablet/launch.py "$@"
"""
README_TABLET = """# Sterowanie tabletem (Linux)

Podglad ekranu tabletu Glamox (zrzuty z API panelu, port 8080) i zdalna obsluga: dotyk, przeciaganie, przewijanie, klawisze, tekst (przez ADB).

1. Rozpakuj, w terminalu w tym folderze: ./start.sh
2. Wpisz adres IP tabletu i haslo administratora panelu Glamox, kliknij Polacz. Lista kontrolna pokaze, co jeszcze trzeba ustawic na tablecie.
3. Na komputerze: sudo apt install adb (bez niego dziala tylko podglad ekranu).

Przygotowanie tabletu (jednorazowo) - ta sama instrukcja jest w oknie aplikacji:
- tablet i komputer w tej samej sieci, aplikacja Glamox uruchomiona na tablecie (udostepnia podglad na porcie 8080),
- Ustawienia > Informacje o tablecie > 7x "Numer kompilacji" > Opcje programisty > wlacz Debugowanie USB i Debugowanie ADB przez siec (port 5555);
  bez takiej opcji: jednorazowo kablem USB: adb tcpip 5555,
- przy pierwszym polaczeniu zaznacz na tablecie "Zawsze zezwalaj z tego komputera" i Zezwalaj.
"""


def files(base, rel):
    p = os.path.join(ROOT, rel)
    if os.path.isfile(p):
        yield p, rel; return
    for d, ds, fs in os.walk(p):
        ds[:] = [x for x in ds if x not in ("__pycache__", "logs")]
        for f in fs:
            if not f.endswith((".pyc", ".log")):
                fp = os.path.join(d, f); yield fp, os.path.relpath(fp, ROOT)


def build(name, top, rels, extra):
    path = os.path.join(OUT, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in rels:
            for fp, arc in files(ROOT, rel):
                zi = zipfile.ZipInfo(f"{top}/{arc}"); zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = (0o755 if arc.endswith((".sh", ".py")) or os.path.basename(arc) == "rpiboot" else 0o644) << 16
                z.writestr(zi, open(fp, "rb").read())
        for arc, txt, mode in extra:
            zi = zipfile.ZipInfo(f"{top}/{arc}"); zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = mode << 16; z.writestr(zi, txt)
    print(name, os.path.getsize(path), "B")


os.makedirs(OUT, exist_ok=True)
build("dali-tool-linux.zip", "dali-tool", ["appwin.py", "install.sh", "tools/dali"],
      [("start.sh", START_DALI, 0o755), ("README.txt", README_DALI, 0o644)])
build("pomiar-baterii-linux.zip", "pomiar-baterii", ["appwin.py", "install.sh", "tools/battery", "wheels"],
      [("start.sh", START_BATTERY, 0o755), ("README.txt", README_BATTERY, 0o644)])
build("sterowanie-tabletem-linux.zip", "sterowanie-tabletem", ["appwin.py", "install.sh", "tools/srvbase.py", "tools/shared.css", "tools/shared.js", "tools/tablet"],
      [("start.sh", START_TABLET, 0o755), ("README.txt", README_TABLET, 0o644)])
build("flash-produkcja-linux.zip", "flash-produkcja", ["appwin.py", "tools/srvbase.py", "tools/appapi.py", "tools/appmenu.js", "tools/updater.py", "tools/i18n.js", "tools/shared.css", "tools/shared.js", "install.sh", "tools/flash", "tools/production", "tools/flashprod"],
      [("start.sh", START_FLASHPROD, 0o755), ("README.txt", README_FLASHPROD, 0o644)])
HUB_RELS = ["appwin.py", "hub.py", "hub", "start.sh", "install.sh", "tools", "wheels", "README.md"]
_h = hashlib.sha256()
for _rel in HUB_RELS:
    for _fp, _arc in sorted(files(ROOT, _rel), key=lambda x: x[1]):
        _h.update(_arc.encode() + b"\0" + open(_fp, "rb").read() + b"\0")
VERSION = _h.hexdigest()[:10]
build("krawwr-tools-linux.zip", "krawwr-tools", HUB_RELS, [("VERSION", VERSION + "\n", 0o644)])
_z = os.path.join(OUT, "krawwr-tools-linux.zip")
# version.json: hub.py porownuje VERSION z zainstalowanym i pobiera paczke, sprawdzajac sha256
_old = {}
try: _old = json.load(open(os.path.join(OUT, "version.json")))
except Exception: pass
import sys as _sys; _sys.path.insert(0, os.path.join(ROOT, "tools")); import updater as _u
_comps = {c: _u.comp_hash(ROOT, c) for c in ("hub",) + _u.TOOL_IDS}
json.dump({"version": VERSION, "components": _comps, "file": "krawwr-tools-linux.zip", "sha256": hashlib.sha256(open(_z, "rb").read()).hexdigest(),
           "size": os.path.getsize(_z), "built": _old.get("built") if _old.get("version") == VERSION else time.strftime("%Y-%m-%d")},
          open(os.path.join(OUT, "version.json"), "w"), indent=1)
# --- rejestr wydan: archiwum ostatnich wersji (do powrotu z poziomu apki) + releases.json
ARCH = os.path.join(OUT, "archive"); os.makedirs(ARCH, exist_ok=True)
KEEP_RELEASES = 8
_rel = []
try: _rel = json.load(open(os.path.join(OUT, "releases.json")))["releases"]
except Exception: pass
_cur = {"version": VERSION, "file": f"archive/krawwr-tools-{VERSION}.zip", "sha256": hashlib.sha256(open(_z, "rb").read()).hexdigest(), "size": os.path.getsize(_z),
        "built": _old.get("built") if _old.get("version") == VERSION else time.strftime("%Y-%m-%d")}
import shutil as _sh
_sh.copyfile(_z, os.path.join(ARCH, f"krawwr-tools-{VERSION}.zip"))
_rel = [_cur] + [r for r in _rel if r["version"] != VERSION]
for r in _rel[KEEP_RELEASES:]:
    try: os.remove(os.path.join(OUT, r["file"]))
    except OSError: pass
json.dump({"releases": _rel[:KEEP_RELEASES]}, open(os.path.join(OUT, "releases.json"), "w"), indent=1)
print("wersja", VERSION, "| wydan w rejestrze:", len(_rel[:KEEP_RELEASES]))
