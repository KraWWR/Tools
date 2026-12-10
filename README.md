# KraWWR Tools

Narzędzia testowe i produkcyjne w jednej paczce. Wersja: **Linux** (Windows – osobna paczka, w przygotowaniu).

| Narzędzie | Opis |
|---|---|
| **DALI Tool** | monitor magistrali DALI i sterowanie, w tym oprawy awaryjne (Lunatone DALI USB) |
| **Pomiar baterii** | ładowanie/rozładowanie akumulatora z dwóch multimetrów (SCPI): U, I, mAh, Wh, wykresy, CSV |
| **Flashowanie** | zapis obrazu na płytkę VX3 / VX4 (CM) przez USB; obraz wskazuje użytkownik |
| **Sterowanie tabletem** | podgląd ekranu i zdalna obsługa tabletu Glamox (API + ADB), z instrukcją przygotowania tabletu |
| **Procedura produkcyjna** | uruchamia pakiet produkcyjny VX3 / VX4 wskazany przez użytkownika, przebieg w oknie |

## Uruchomienie
```
./start.sh            # okno z listą narzędzi
./start.sh dali       # od razu DALI Tool
./start.sh battery    # od razu Pomiar baterii
./start.sh flash      # od razu Flashowanie
./start.sh production # od razu Procedura produkcyjna
./start.sh tablet     # od razu Sterowanie tabletem
```
Wymagania: Python 3, Chrome/Edge/Brave (okno aplikacji; bez nich otworzy się zwykła przeglądarka).
Przy pierwszym uruchomieniu `pyserial` instaluje się sam (offline, z `wheels/`) do `~/.glamox-tools/venv`.

**DALI Tool** – jednorazowo reguła udev (dostęp do interfejsu bez roota):
`sudo cp tools/dali/99-lunatone-dali.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger`

**Pomiar baterii** – jeden miernik na V DC, drugi na A DC; rola jest wykrywana automatycznie. Wersja przeglądarkowa bez instalacji (Chrome/Edge, Web Serial): `battery/` na stronie projektu.

**Flashowanie** – wymaga `rpiboot` z folderem `mass-storage-gadget64` w `~/usbboot` (lub `RPIBOOT_DIR`), `pkexec`/`sudo`, `xz` dla `.img.xz`. Zapis idzie wyłącznie na urządzenie USB 0a5c:0104.
**Procedura produkcyjna** – pakiet (skrypty, `.swu`, `venv`, dane dostępowe) nie jest częścią narzędzia; wskazujesz folder w oknie.

## Instalacja jako aplikacja
`./install.sh` dodaje wpisy w menu aplikacji (z ikonami) dla narzędzi z paczki; kliknij prawym → „Dodaj do ulubionych”, żeby przypiąć do paska. `./install.sh flash production` – tylko wybrane, `./install.sh --uninstall` – usuwa.

## Dane i bezpieczeństwo
Serwery słuchają wyłącznie na 127.0.0.1 i wymagają losowego tokenu. Profile okien i logi: `~/.glamox-tools/`.
Zamknięcie okna kończy proces.

## Struktura
`start.sh`, `hub.py` + `hub/` (lista narzędzi), `appwin.py` (okno aplikacji), `tools/dali/`, `tools/battery/`, `index.html` (strona pobierania).
Nowe narzędzie = wpis w `TOOLS` w `hub.py` + folder w `tools/`.
