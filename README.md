# Glamox Tools

Narzędzia testowe i produkcyjne w jednej paczce. Wersja: **Linux** (Windows – osobna paczka, w przygotowaniu).

| Narzędzie | Opis |
|---|---|
| **DALI Tool** | monitor magistrali DALI i sterowanie, w tym oprawy awaryjne (Lunatone DALI USB) |
| **Pomiar baterii** | ładowanie/rozładowanie akumulatora z dwóch multimetrów (SCPI): U, I, mAh, Wh, wykresy, CSV |
| Flashowanie, Procedura produkcyjna | wkrótce |

## Uruchomienie
```
./start.sh            # okno z listą narzędzi
./start.sh dali       # od razu DALI Tool
./start.sh battery    # od razu Pomiar baterii
```
Wymagania: Python 3, Chrome/Edge/Brave (okno aplikacji; bez nich otworzy się zwykła przeglądarka).
Przy pierwszym uruchomieniu `pyserial` instaluje się sam (offline, z `wheels/`) do `~/.glamox-tools/venv`.

**DALI Tool** – jednorazowo reguła udev (dostęp do interfejsu bez roota):
`sudo cp tools/dali/99-lunatone-dali.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger`

**Pomiar baterii** – jeden miernik na V DC, drugi na A DC; rola jest wykrywana automatycznie. Wersja przeglądarkowa bez instalacji (Chrome/Edge, Web Serial): `battery/` na stronie projektu.

## Dane i bezpieczeństwo
Serwery słuchają wyłącznie na 127.0.0.1 i wymagają losowego tokenu. Profile okien i logi: `~/.glamox-tools/`.
Zamknięcie okna kończy proces.

## Struktura
`start.sh`, `hub.py` + `hub/` (lista narzędzi), `appwin.py` (okno aplikacji), `tools/dali/`, `tools/battery/`, `index.html` (strona pobierania).
Nowe narzędzie = wpis w `TOOLS` w `hub.py` + folder w `tools/`.
