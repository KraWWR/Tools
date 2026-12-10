#!/bin/bash
# Instalacja KraWWR Tools jako aplikacji (Linux): wpisy w menu aplikacji + ikony, do przypięcia do paska.
# Użycie: ./install.sh [narzędzie ...]   (dali battery flash production hub; domyślnie wszystkie obecne w paczce)
#         ./install.sh --uninstall       (usuwa wpisy, ikony i skopiowane pliki)
set -e
SRC="$(dirname "$(readlink -f "$0")")"
DEST="$HOME/.local/share/krawwr-tools"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
# id|nazwa|opis|StartupWMClass|ikona|pyserial?
TOOLS='hub|KraWWR Tools|Menu narzędzi testowych i produkcyjnych|glamox-tools|hub/icon.svg|1
dali|DALI Tool|Monitor magistrali DALI i sterowanie (Lunatone DALI USB)|dali-tool|tools/dali/icon.svg|0
battery|Pomiar baterii|Ładowanie i rozładowanie akumulatora (2 multimetry SCPI)|krawwr-battery|tools/battery/icon.svg|1
flash|Flashowanie VX3/VX4|Zapis obrazu systemu na płytkę CM przez USB|krawwr-flash|tools/flash/icon.svg|0
production|Procedura produkcyjna|Procedura produkcyjna VX3/VX4|krawwr-production|tools/production/icon.svg|0'

if [ "$1" = "--uninstall" ]; then
  echo "$TOOLS" | while IFS='|' read -r id _; do rm -f "$APPS/krawwr-$id.desktop" "$ICONS/krawwr-$id.svg"; done
  rm -rf "$DEST"; update-desktop-database "$APPS" 2>/dev/null || true
  echo "Usunięto. (Dane i profile okien: ~/.glamox-tools – do ręcznego usunięcia.)"; exit 0
fi
command -v python3 >/dev/null || { echo "Brak python3"; exit 1; }

WANT=" $* "
mkdir -p "$DEST" "$APPS" "$ICONS" "$DEST/bin"
for f in appwin.py hub.py hub tools wheels; do [ -e "$SRC/$f" ] && cp -a "$SRC/$f" "$DEST/"; done
n=0
while IFS='|' read -r id name desc wmc icon ser; do
  [ -z "$id" ] && continue
  [ "$WANT" != "  " ] && [[ "$WANT" != *" $id "* ]] && continue
  case $id in hub) entry="hub.py" ;; *) entry="tools/$id/launch.py" ;; esac
  [ -f "$DEST/$entry" ] && [ -f "$DEST/$icon" ] || continue
  cp "$DEST/$icon" "$ICONS/krawwr-$id.svg"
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
  cat > "$APPS/krawwr-$id.desktop" <<D
[Desktop Entry]
Type=Application
Name=$name
Comment=$desc
Exec=$DEST/bin/krawwr-$id
Icon=krawwr-$id
Terminal=false
Categories=Utility;Electronics;
StartupWMClass=$wmc
D
  echo "Zainstalowano: $name"; n=$((n+1))
done <<< "$TOOLS"
[ $n -gt 0 ] || { echo "Nie znaleziono narzędzi do instalacji"; exit 1; }
update-desktop-database "$APPS" 2>/dev/null || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo "Gotowe. Znajdź aplikacje w menu (Aktywności → wpisz nazwę), kliknij prawym → „Dodaj do ulubionych”, żeby przypiąć do paska."
