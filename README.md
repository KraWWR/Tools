# KraWWR Tools

Narzędzia testowe i produkcyjne w jednej paczce. Wersja: **Linux** (Windows – osobna paczka, w przygotowaniu).

| Narzędzie | Opis |
|---|---|
| **DALI Tool** | monitor magistrali DALI i sterowanie, w tym oprawy awaryjne (Lunatone DALI USB) |
| **Pomiar baterii** | ładowanie/rozładowanie akumulatora z dwóch multimetrów (SCPI): U, I, mAh, Wh, wykresy, CSV |
| **Flash / Produkcja** | jedna aplikacja z przełącznikiem **FLASH / PROD**: zapis obrazu na płytkę VX3 / VX4 (CM) przez USB albo procedura produkcyjna; biblioteka plików OS w `~/Vertex-OS` |
| **Sterowanie tabletem** | podgląd ekranu i zdalna obsługa tabletu Glamox (API + ADB), z instrukcją przygotowania tabletu |
| **Druk 3D** | katalog części do druku (GitHub + własne STL, podgląd 3D), zestaw i stół z szacunkiem filamentu/czasu, **„Otwórz w Bambu Studio”**: z układu na stole powstaje projekt .3mf (pozycje, obroty, profil z projektu części) otwierany w Bambu Studio, gdzie robisz slicing i wysyłkę do drukarki; historia druków |

## Uruchomienie
```
./start.sh            # okno z listą narzędzi
./start.sh dali       # od razu DALI Tool
./start.sh battery    # od razu Pomiar baterii
./start.sh flashprod  # od razu Flash / Produkcja (przełącznik FLASH / PROD)
./start.sh tablet     # od razu Sterowanie tabletem
./start.sh print3d    # od razu Druk 3D
```
Wymagania: Python 3, Chrome/Edge/Brave (okno aplikacji; bez nich otworzy się zwykła przeglądarka).
Przy pierwszym uruchomieniu `pyserial` instaluje się sam (offline, z `wheels/`) do `~/.glamox-tools/venv`.

**DALI Tool** – jednorazowo reguła udev (dostęp do interfejsu bez roota):
`sudo cp tools/dali/99-lunatone-dali.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger`

**Pomiar baterii** – jeden miernik na V DC, drugi na A DC; rola jest wykrywana automatycznie. Wersja przeglądarkowa bez instalacji (Chrome/Edge, Web Serial): `battery/` na stronie projektu.

**Biblioteka OS** – domyślnie `~/Vertex-OS` (zmiana folderu w oknie): `Obrazy-flash/VX3|VX4` (.img do flashowania), `Aktualizacje-swu/` (VX3, VX4, Vertex-5.x). Lista, ścieżka i „Otwórz folder” w oknie.

**Flashowanie (tryb FLASH)** – wymaga `rpiboot` z folderem `mass-storage-gadget64` w `~/usbboot` (lub `RPIBOOT_DIR`), `pkexec`/`sudo`, `xz` dla `.img.xz`. Zapis idzie wyłącznie na urządzenie USB 0a5c:0104.
**Procedura produkcyjna (tryb PROD)** – pakiet (skrypty, `.swu`, `venv`, dane dostępowe) nie jest częścią narzędzia; wskazujesz folder w oknie.

## Ustawienia aplikacji, wersje i powrót
Każda aplikacja ma w nagłówku **←** (powrót do okna Tools) i **⚙** (ustawienia): język, motyw, wersja.
- **Sprawdzone – działa:** dodaje Twoją reakcję 👍 pod wpisem „Wersja <numer>” w GitHub Issues repozytorium `KraWWR/Tools` (jedna osoba = jeden głos). Wymaga osobistego tokenu GitHub (fine-grained, repozytorium KraWWR/Tools, Issues: Read and write), wklejanego w ⚙; zapis w `~/.glamox-tools/github.json` (0600), wysyłany wyłącznie do api.github.com. Liczniki widać w ⚙ i na stronie projektu (sekcja „Wersje i potwierdzenia”).
- **Wróć do starszej wersji:** do 3 starszych wersji potwierdzonych przez co najmniej jedną osobę; paczka jest pobierana ze strony (`downloads/archive/`), weryfikowana sha256 i podmieniana (z kopią zapasową). Po powrocie zamknij aplikację i uruchom ją ponownie.
- **Historia zmian:** ⚙ → „Historia zmian” (wyszukiwanie, filtr obszaru); dane w `tools/changelog.json` (najnowsze wydanie na górze, PL+EN) – dopisuj wpis przy każdym wydaniu.
- Rejestr wydań: `downloads/releases.json` + `downloads/archive/` tworzy `build_zips.py` (8 ostatnich wersji).

## Instalacja jako aplikacja
`./install.sh` dodaje wpisy w menu aplikacji (z ikonami) dla narzędzi z paczki; kliknij prawym → „Dodaj do ulubionych”, żeby przypiąć do paska. `./install.sh flashprod` – tylko wybrane, `./install.sh --uninstall` – usuwa.

## Dane i bezpieczeństwo
Serwery słuchają wyłącznie na 127.0.0.1 i wymagają losowego tokenu. Profile okien i logi: `~/.glamox-tools/`.
Zamknięcie okna kończy proces.

## Struktura
`start.sh`, `hub.py` + `hub/` (lista narzędzi), `appwin.py` (okno aplikacji), `tools/dali/`, `tools/battery/`, `index.html` (strona pobierania).
Nowe narzędzie = wpis w `TOOLS` w `hub.py` + folder w `tools/`.
