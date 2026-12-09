# Battery Tool

Pomiar ładowania i rozładowania akumulatora z dwóch multimetrów (SCPI przez port szeregowy): napięcie, prąd, pojemność (mAh), energia (Wh), wykresy na żywo, eksport CSV/PNG.

## Wersja A – aplikacja lokalna (działa w każdej przeglądarce)
1. Pobierz ZIP: https://github.com/KraWWR/battery-tool/archive/refs/heads/main.zip (albo **Code → Download ZIP**) i rozpakuj.
2. **Windows:** dwuklik `START.bat`. **Linux/macOS:** `./start.sh`.
   Potrzebny jest Python 3.8+ (pyserial doinstaluje się sam z folderu `wheels`).
3. Otworzy się **osobne okno aplikacji** (Edge/Chrome w trybie aplikacji; w razie braku – zwykła przeglądarka). Zamknięcie okna kończy program. Kliknij „Podłącz”, wybierz port miernika.
   Jeden miernik ustaw na **V DC**, drugi na **A DC** – rola jest wykrywana automatycznie.

## Wersja B – bez instalacji (tylko Chrome/Edge)
https://krawwr.github.io/battery-tool/ – korzysta z Web Serial. Nie działa w Firefoksie ani w Chrome/Chromium zainstalowanym jako snap (Linux) – wtedy użyj wersji A.

## Dane
Pomiar zapisuje się na bieżąco w przeglądarce (po odświeżeniu można wznowić). CSV ma format `Time (s);Voltage (V);Current (A)`. Stare pliki CSV można przeciągnąć na okno.

Zabezpieczenia wersji A: serwer słucha tylko na 127.0.0.1 i wymaga losowego tokenu.
