#!/bin/bash
# Uruchamiany jako root (pkexec) przez flash_server.py. Zapisuje WYLACZNIE na urzadzenie USB 0a5c:0104 (CM4 w trybie mass-storage).
# Uzycie: flash_helper.sh <obraz .img|.img.xz> <rpiboot> <katalog gadget> <rozmiar po rozpakowaniu w bajtach>
IMG="$1"; RPIBOOT="$2"; GADGET="$3"; TOTAL="$4"
say() { echo "$*"; }
fail() { echo "ERR: $*"; exit 1; }
[ "$(id -u)" = 0 ] || fail "Brak uprawnien roota"
[ -f "$IMG" ] || fail "Brak pliku obrazu: $IMG"

usb_has() { # $1=vid $2=pid...
  local d vid pid
  for d in /sys/bus/usb/devices/*; do
    [ -f "$d/idVendor" ] || continue
    vid=$(cat "$d/idVendor"); pid=$(cat "$d/idProduct")
    [ "$vid" = "$1" ] || continue
    shift_pids="${*:2}"; for p in $shift_pids; do [ "$pid" = "$p" ] && return 0; done
  done
  return 1
}
find_dev() { # blok skojarzony z 0a5c:0104
  local d b
  for d in /sys/bus/usb/devices/*; do
    [ "$(cat "$d/idVendor" 2>/dev/null)" = 0a5c ] && [ "$(cat "$d/idProduct" 2>/dev/null)" = 0104 ] || continue
    b=$(find -L "$d" -maxdepth 9 -name block -type d 2>/dev/null | head -1)
    [ -n "$b" ] && [ -n "$(ls "$b" 2>/dev/null | head -1)" ] && [ -b "/dev/$(ls "$b" | head -1)" ] && { echo "/dev/$(ls "$b" | head -1)"; return 0; }
  done
  return 1
}

trap 'systemctl start udisks2 2>/dev/null' EXIT
say "STEP stop-udisks"; systemctl stop udisks2 2>/dev/null; sleep 1

if usb_has 0a5c 0104; then
  say "CM4 juz w trybie mass-storage (bez rpiboot)"
elif usb_has 0a5c 2764 2711 2763; then
  say "STEP rpiboot"
  [ -x "$RPIBOOT" ] || fail "rpiboot nie znaleziony: $RPIBOOT"
  "$RPIBOOT" -d "$GADGET" || fail "rpiboot zakonczyl sie bledem"
  sleep 2; udevadm settle --timeout=10 2>/dev/null
else
  fail "Nie wykryto CM4 na USB (jumper EMMC_DISABLE, zasilanie, kabel w USB-OTG)"
fi

say "STEP wait-dev"
DEV=""
for i in $(seq 1 30); do DEV=$(find_dev) && break; DEV=""; sleep 1; done
[ -n "$DEV" ] || fail "CM4 nie pojawil sie jako urzadzenie blokowe w ciagu 30 s"
DSZ=$(blockdev --getsize64 "$DEV" 2>/dev/null || echo 0)
say "DEV $DEV $DSZ"
[ "$DSZ" -gt 0 ] || fail "Urzadzenie $DEV ma rozmiar 0 (eMMC niedostepny?)"
[ "$TOTAL" -le "$DSZ" ] || fail "Obraz ($TOTAL B) jest wiekszy niz eMMC ($DSZ B)"
for p in "$DEV"?* "$DEV"p*; do umount "$p" 2>/dev/null; done
sleep 1

say "STEP write"
case "$IMG" in
  *.xz) xz -dc "$IMG" | dd of="$DEV" bs=4M conv=fsync status=progress; rc=("${PIPESTATUS[@]}"); [ "${rc[0]}" = 0 ] && [ "${rc[1]}" = 0 ] || fail "Zapis nieudany (xz=${rc[0]} dd=${rc[1]})";;
  *) dd if="$IMG" of="$DEV" bs=4M conv=fsync status=progress || fail "Zapis nieudany (dd)";;
esac
say "STEP sync"; sync
say "DONE"
