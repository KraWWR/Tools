#!/bin/bash
# Instalacja KraWWR Tools jako aplikacji (Linux): wpisy w menu + ikony; opcjonalnie skrót na pulpicie i przypięcie do paska.
# Użycie: ./install.sh [narzędzie ...] [--desktop] [--pin] [--yes]    (narzędzia: hub dali battery flashprod bambu print3d)
#   bez argumentów: pyta w okienku (lub w terminalu), co zainstalować, czy zrobić skrót i czy przypiąć do paska
#   --yes: bez pytań (menu dla wszystkich z paczki; skrót/przypięcie tylko gdy podano --desktop / --pin)
#   --uninstall: usuwa wpisy, skróty, ikony i skopiowane pliki
set -e
SRC="$(dirname "$(readlink -f "$0")")"
DEST="$HOME/.local/share/krawwr-tools"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
DESK="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
# id|nazwa|opis|StartupWMClass|ikona|pyserial?
TOOLS='hub|KraWWR Tools|Menu narzędzi testowych i produkcyjnych|krawwr-tools|hub/icon.svg|1
dali|DALI Tool|Monitor magistrali DALI i sterowanie (Lunatone DALI USB)|dali-tool|tools/dali/icon.svg|0
battery|Pomiar baterii|Ładowanie i rozładowanie akumulatora (2 multimetry SCPI)|krawwr-battery|tools/battery/icon.svg|1
flashprod|Flash / Produkcja VX3/VX4|Flashowanie obrazu (CM przez USB) i procedura produkcyjna, przelacznik FLASH/PROD|krawwr-flashprod|tools/flashprod/icon.svg|0
tablet|Sterowanie tabletem|Podgląd i zdalna obsługa tabletu Glamox|krawwr-tablet|tools/tablet/icon.svg|0
bambu|Bambu Studio|Slicer do drukarek 3D Bambu Lab|BambuStudio|tools/bambu/icon.svg|0
print3d|Druk 3D|Katalog części, podgląd druku, kamera i status drukarki Bambu Lab|krawwr-print3d|tools/print3d/icon.svg|0'

GUI=0; [ ! -t 0 ] && command -v zenity >/dev/null && GUI=1
msg() { echo "$1"; [ $GUI = 1 ] && zenity --info --title="KraWWR Tools" --no-markup --text="$1" 2>/dev/null || true; }

PICK=(); DOSHORT=0; DOPIN=0; YES=0; UN=0
for a in "$@"; do case $a in --desktop) DOSHORT=1;; --pin) DOPIN=1;; --yes) YES=1;; --uninstall) UN=1;; -*) echo "Nieznana opcja $a"; exit 1;; *) PICK+=("$a");; esac; done

unpin() { # $1 = id.desktop
  command -v gsettings >/dev/null || return 0
  python3 - "$1" <<'P' 2>/dev/null || true
import ast, subprocess, sys
cur = ast.literal_eval(subprocess.check_output(["gsettings", "get", "org.gnome.shell", "favorite-apps"], text=True))
new = [x for x in cur if x != sys.argv[1]]
if new != cur: subprocess.run(["gsettings", "set", "org.gnome.shell", "favorite-apps", str(new)])
P
}
pin() { # $1 = id.desktop
  command -v gsettings >/dev/null || return 1
  python3 - "$1" <<'P'
import ast, subprocess, sys
cur = ast.literal_eval(subprocess.check_output(["gsettings", "get", "org.gnome.shell", "favorite-apps"], text=True))
if sys.argv[1] not in cur: subprocess.run(["gsettings", "set", "org.gnome.shell", "favorite-apps", str(cur + [sys.argv[1]])], check=True)
P
}

if [ $UN = 1 ]; then
  echo "$TOOLS" | while IFS='|' read -r id _; do unpin "krawwr-$id.desktop"; rm -f "$APPS/krawwr-$id.desktop" "$DESK/krawwr-$id.desktop" "$ICONS/krawwr-$id.svg"; done
  rm -rf "$DEST"; update-desktop-database "$APPS" 2>/dev/null || true
  msg "Usunięto. (Dane i profile okien: ~/.glamox-tools – do ręcznego usunięcia.)"; exit 0
fi
command -v python3 >/dev/null || { echo "Brak python3"; exit 1; }

# kontrola wymagań systemowych (nic nie instalujemy bez wiedzy użytkownika - pokazujemy gotową komendę)
WARN=""; APT=""
python3 -c "import venv, ensurepip" 2>/dev/null || { WARN="$WARN\n- brak python3-venv"; APT="$APT python3-venv"; }
command -v pkexec >/dev/null || command -v sudo >/dev/null || WARN="$WARN\n- brak pkexec/sudo (potrzebne do Flashowania)"
if [ -x "$SRC/tools/flash/usbboot/rpiboot" ] && ldd "$SRC/tools/flash/usbboot/rpiboot" 2>/dev/null | grep -q "not found"; then WARN="$WARN\n- brak bibliotek dla rpiboot (libusb)"; APT="$APT libusb-1.0-0 libcap2"; fi
[ -d "$SRC/tools/tablet" ] && ! command -v adb >/dev/null && { WARN="$WARN\n- brak adb (Sterowanie tabletem: bez niego tylko podgląd, bez dotyku)"; APT="$APT adb"; }
command -v xdotool >/dev/null || command -v wmctrl >/dev/null || { WARN="$WARN\n- brak xdotool (opcja „ukryj okno po wyborze” nie zminimalizuje okna Tools)"; APT="$APT xdotool"; }
command -v xz >/dev/null || { WARN="$WARN\n- brak xz (potrzebne tylko do obrazów .img.xz)"; APT="$APT xz-utils"; }
find_browser() { for b in google-chrome google-chrome-stable microsoft-edge brave-browser chromium chromium-browser; do command -v $b >/dev/null && return 0; done; return 1; }
find_browser || WARN="$WARN\n- brak Chrome/Edge/Brave: narzędzia otworzą się w zwykłej przeglądarce (działają, ale nie jako okno aplikacji)"

# narzędzia obecne w paczce
AVAIL=()
while IFS='|' read -r id name desc wmc icon ser; do
  case $id in hub) e="hub.py" ;; *) e="tools/$id/launch.py" ;; esac
  [ -f "$SRC/$e" ] && [ -f "$SRC/$icon" ] && AVAIL+=("$id|$name")
done <<< "$TOOLS"
[ ${#AVAIL[@]} -gt 0 ] || { msg "Nie znaleziono narzędzi do instalacji"; exit 1; }

if [ ${#PICK[@]} -eq 0 ]; then
  if [ $YES = 0 ] && [ ${#AVAIL[@]} -gt 1 ] && [ $GUI = 1 ]; then
    args=(); for x in "${AVAIL[@]}"; do args+=(TRUE "${x%%|*}" "${x#*|}"); done
    sel=$(zenity --list --checklist --title="KraWWR Tools – instalacja" --text="Które aplikacje dodać do menu?" --column="" --column="id" --column="Aplikacja" --hide-column=2 --print-column=2 --separator=" " --width=460 --height=360 "${args[@]}") || exit 0
    read -ra PICK <<< "$sel"
  else
    for x in "${AVAIL[@]}"; do PICK+=("${x%%|*}"); done
  fi
fi
[ ${#PICK[@]} -gt 0 ] || exit 0

if [ $YES = 0 ] && [ $DOSHORT = 0 ] && [ $DOPIN = 0 ]; then
  if [ $GUI = 1 ]; then
    o=$(zenity --list --checklist --title="KraWWR Tools – instalacja" --text="Dodatkowe opcje:" --column="" --column="id" --column="Opcja" --hide-column=2 --print-column=2 --separator=" " --width=520 --height=250 \
      FALSE short "Skrót na pulpicie" FALSE pin "Przypnij do paska (menu „KraWWR Tools”, a bez niego – wybrane aplikacje)") || exit 0
    [[ " $o " == *" short "* ]] && DOSHORT=1; [[ " $o " == *" pin "* ]] && DOPIN=1
  elif [ -t 0 ]; then
    read -r -p "Skrót na pulpicie? [t/N] " r; [[ $r =~ ^[tTyY] ]] && DOSHORT=1
    read -r -p "Przypiąć do paska? [t/N] " r; [[ $r =~ ^[tTyY] ]] && DOPIN=1
  fi
fi

mkdir -p "$DEST/bin" "$APPS" "$ICONS"
for f in appwin.py hub.py hub tools wheels; do [ -e "$SRC/$f" ] && cp -a "$SRC/$f" "$DEST/"; done
# Zapis wpisu .desktop tylko gdy treść się zmieniła (przypięty launcher nie lubi nadpisywania na żywo).
write_desktop() { # id name desc wmc actions
  local id="$1" f="$APPS/krawwr-$1.desktop" t; t="$(mktemp)"
  { printf '[Desktop Entry]\nType=Application\nName=%s\nComment=%s\nExec=%s/bin/krawwr-%s\nIcon=krawwr-%s\nTerminal=false\nCategories=Utility;Electronics;\nStartupWMClass=%s\n' "$2" "$3" "$DEST" "$id" "$id" "$4"
    [ -n "$5" ] && printf '%s' "$5"; } > "$t"
  cmp -s "$t" "$f" 2>/dev/null && rm -f "$t" || mv "$t" "$f"
}
# stary launcher „Podgląd drukarki” zastąpił Druk 3D
rm -f "$APPS/krawwr-printcam.desktop" "$DESK/krawwr-printcam.desktop" "$ICONS/krawwr-printcam.svg" "$DEST/bin/krawwr-printcam"; unpin krawwr-printcam.desktop
LIST=""; DONE=()
while IFS='|' read -r id name desc wmc icon ser; do
  [[ " ${PICK[*]} " == *" $id "* ]] || continue
  case $id in hub) entry="hub.py" ;; *) entry="tools/$id/launch.py" ;; esac
  [ -f "$DEST/$entry" ] && [ -f "$SRC/$icon" ] || continue
  cp "$SRC/$icon" "$ICONS/krawwr-$id.svg"
  if [ "$ser" = 1 ]; then
    cat > "$DEST/bin/krawwr-$id" <<W
#!/bin/sh
cd "$DEST" || exit 1
V="\$HOME/.glamox-tools/venv"
if ! "\$V/bin/python" -c "import serial" 2>/dev/null; then
  python3 -m venv "\$V" && "\$V/bin/pip" install -q --no-index --find-links wheels pyserial || "\$V/bin/pip" install -q pyserial || exit 1
fi
exec "\$V/bin/python" $entry "\$@"
W
  else
    printf '#!/bin/sh\ncd "%s" || exit 1\nexec python3 %s "$@"\n' "$DEST" "$entry" > "$DEST/bin/krawwr-$id"
  fi
  chmod +x "$DEST/bin/krawwr-$id"
  [ "$id" = hub ] || write_desktop "$id" "$name" "$desc" "$wmc" ""   # wpis hub powstaje po pętli (ma akcje do pozostałych)
  LIST="$LIST\n - $name"; DONE+=("$id")
done <<< "$TOOLS"
[ ${#DONE[@]} -gt 0 ] || { msg "Nie zainstalowano niczego"; exit 1; }
if [[ " ${DONE[*]} " == *" hub "* ]]; then
  ACT=""; ACTS=""
  while IFS='|' read -r id name _; do
    [ "$id" = hub ] && continue; [[ " ${DONE[*]} " == *" $id "* ]] || continue
    ACTS="$ACTS$id;"; ACT="$ACT$(printf '\n[Desktop Action %s]\nName=%s\nExec=%s/bin/krawwr-%s\n' "$id" "$name" "$DEST" "$id")"
  done <<< "$TOOLS"
  [ -n "$ACTS" ] && ACT="$(printf 'Actions=%s\n%s\n' "$ACTS" "$ACT")"
  write_desktop hub "KraWWR Tools" "Menu narzędzi testowych i produkcyjnych" "krawwr-tools" "$ACT"
fi

update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

EXTRA=""
if [ $DOSHORT = 1 ]; then
  mkdir -p "$DESK"
  for id in "${DONE[@]}"; do
    cp "$APPS/krawwr-$id.desktop" "$DESK/krawwr-$id.desktop"; chmod +x "$DESK/krawwr-$id.desktop"
    gio set "$DESK/krawwr-$id.desktop" metadata::trusted true 2>/dev/null || true
  done
  EXTRA="$EXTRA\nSkróty na pulpicie: $DESK"
fi
if [ $DOPIN = 1 ]; then
  P=("${DONE[@]}"); [[ " ${DONE[*]} " == *" hub "* ]] && P=(hub)
  ok=1; for id in "${P[@]}"; do pin "krawwr-$id.desktop" || ok=0; done
  [ $ok = 1 ] && EXTRA="$EXTRA\nPrzypięto do paska: ${P[*]}" || EXTRA="$EXTRA\nNie udało się przypiąć do paska (prawy klik na wpisie w menu → Dodaj do ulubionych)."
fi
[ -z "$EXTRA" ] && EXTRA="\nPrzypięcie do paska: Aktywności → wpisz nazwę → prawy klik → Dodaj do ulubionych."
[ -n "$WARN" ] && { EXTRA="$EXTRA\n\nUwaga – czego brakuje w systemie:$WARN"; [ -n "$APT" ] && EXTRA="$EXTRA\nDoinstaluj: sudo apt install$APT"; }
msg "$(printf "Zainstalowano:$LIST\n$EXTRA\n\nJeśli nie widać wpisu w menu, wyloguj się i zaloguj ponownie.")"
