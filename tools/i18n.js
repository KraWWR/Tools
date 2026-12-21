/* Wspolne ustawienia wygladu narzedzi: motyw (ciemny/jasny) i jezyk (PL/EN) ustawiane w hubie (kolo zebate).
   Odczyt: POST /api/ui -> {lang, theme}. Jezyk EN tlumaczy tekst interfejsu slownikiem (dokladne dopasowanie
   napisu); komunikaty zlozone z wartosci i bledy z serwera zostaja po polsku. */
(function(){
const TKN=(typeof TK!=='undefined')?TK:(typeof TOKEN!=='undefined'?TOKEN:((document.querySelector('meta[name=token]')||{}).content||null));
if(!TKN) return;
const EN={
/* --- wspolne --- */
'Napięcie':'Voltage','Prąd':'Current','Moc':'Power','Tryb':'Mode','Pojemność':'Capacity','Energia':'Energy','Czas':'Time','Próbki':'Samples',
'Odśwież':'Refresh','Anuluj':'Cancel','Wyślij':'Send','Wyczyść':'Clear','Stop':'Stop','Start':'Start','Błąd:':'Error:','Rozłącz':'Disconnect','Podłącz':'Connect',
'Dziennik':'Log','Dane':'Data','Pomiar':'Measurement','Postęp':'Progress','Przebieg':'Run','Odpowiedzi':'Answers','Potwierdź':'Confirm',
'nie wybrano':'not selected','gotowy':'ready','gotowa':'ready','rozłączony':'disconnected','łączenie…':'connecting…',
/* --- Battery --- */
'Battery Tool – pomiar ładowania i rozładowania':'Battery Tool – charge and discharge measurement',
'Pomiar ładowania i rozładowania akumulatora':'Battery charge and discharge measurement',
'⭳ Pobierz aplikację':'⭳ Download the app','Mierniki':'Meters','SCPI · port szeregowy':'SCPI · serial port',
'— brak miernika —':'— no meter —','⇄ Zamień role':'⇄ Swap roles','Tryb demo':'Demo mode','Wyłącz demo':'Turn demo off',
'Co ile próbkować':'Sampling interval','Prędkość portu':'Port speed','Jednostka napięcia':'Voltage unit','Jednostka prądu':'Current unit',
'Napięcie zawsze dodatnie (V)':'Voltage always positive (V)','Prąd zawsze dodatni (A)':'Current always positive (A)','Folder zapisu (CSV i wykres)':'Save folder (CSV and chart)','Zmień…':'Change…','Wybierz folder zapisu':'Select the save folder','Wybierz ten folder':'Select this folder','~/Downloads (domyślny)':'~/Downloads (default)','▶ Start':'▶ Start','■ Stop':'■ Stop','▶ Wznów':'▶ Resume',
'Zostaw tę kartę widoczną i nie usypiaj komputera na czas pomiaru. Dane zapisują się na bieżąco w przeglądarce.':'Keep this window visible and do not let the computer sleep during the measurement. Data is saved continuously in the browser.',
'⭳ CSV':'⭳ CSV','⭳ Wykres PNG':'⭳ Chart PNG','Otwórz zapisany plik CSV…':'Open a saved CSV file…',
'Format CSV jest taki sam jak w starym measure.py (średniki,':'The CSV format is the same as in the old measure.py (semicolons,',
'). Można też przeciągnąć plik na okno.':'). You can also drag a file onto the window.',
'brak danych':'no data','Przebiegi':'Charts','Rozdziel wykresy':'Split charts','cały pomiar':'whole measurement','ostatnie 10 min':'last 10 min','ostatnia 1 h':'last 1 h',
'Najedź na wykres, żeby odczytać wartości.':'Hover over the chart to read values.',
'Podłącz mierniki (albo uruchom tryb demo) i naciśnij Start.':'Connect the meters (or start demo mode) and press Start.',
'Wybierz port miernika':'Select the meter port','Pokaż pojemność na osobnym wykresie':'Show capacity on a separate chart','Zakres osi czasu':'Time axis range',
'oba mierniki połączone':'both meters connected','1 miernik połączony':'1 meter connected','brak mierników':'no meters',
'Brak portów szeregowych – sprawdź kabel USB i naciśnij Odśwież.':'No serial ports – check the USB cable and press Refresh.',
'Utracono połączenie z miernikiem.':'Connection to the meter was lost.','Podłącz przynajmniej jeden miernik albo włącz tryb demo.':'Connect at least one meter or turn on demo mode.',
'Start pomiaru.':'Measurement started.','Stop pomiaru.':'Measurement stopped.','Błąd odczytu – pomijam próbkę.':'Read error – skipping the sample.',
'⚡ ładowanie':'⚡ charging','▼ rozładowanie':'▼ discharging','brak prądu':'no current','Brak danych do zapisania.':'No data to save.',
'Zatrzymaj pomiar przed zamianą.':'Stop the measurement before swapping.','Zamieniono role mierników.':'Meter roles swapped.',
'Tryb z lokalnym serwerem – działa w każdej przeglądarce. Ustaw jeden miernik na V DC, drugi na A DC. Rolę wykrywam sam.':'Local server mode – works in any browser. Set one meter to V DC and the other to A DC. The role is detected automatically.',
'Ustaw jeden miernik na V DC, drugi na A DC. Rolę wykrywam sam.':'Set one meter to V DC and the other to A DC. The role is detected automatically.',
'szukam portów…':'looking for ports…','Pięć błędów odczytu z rzędu – sprawdź kable i mierniki.':'Five read errors in a row – check the cables and meters.',
'Brak odpowiedzi na *IDN? – sprawdź prędkość portu i kabel.':'No response to *IDN? – check the port speed and cable.',
/* --- Flash --- */
'Flashowanie – VX3 / VX4':'Flashing – VX3 / VX4','Flashowanie':'Flashing','VX3 / VX4 – zapis obrazu na eMMC przez USB':'VX3 / VX4 – write an image to eMMC over USB',
'sprawdzam USB…':'checking USB…','1. Płytka':'1. Board','2. Obraz systemu':'2. System image','Wybierz plik .img / .img.xz…':'Select an .img / .img.xz file…',
'Obrazów nie dołączamy do narzędzia – wskaż plik, który ma trafić na płytkę.':'Images are not bundled with the tool – select the file to write to the board.',
'3. Przygotuj CM':'3. Prepare the CM','Załóż jumper EMMC_DISABLE (BOOT).':'Fit the EMMC_DISABLE (BOOT) jumper.','Kabel USB do portu USB-OTG (nie Ethernet).':'USB cable to the USB-OTG port (not Ethernet).',
'Podaj zasilanie na CM.':'Power up the CM.','⚡ Flashuj':'⚡ Flash','Gotowy. Wybierz płytkę i obraz.':'Ready. Select a board and an image.',
'Zatrzymuję automontowanie':'Stopping automount','Czekam na urządzenie':'Waiting for the device','Wybierz obraz systemu':'Select the system image',
'Wybierz płytkę.':'Select a board.','Wybierz obraz.':'Select an image.','Brak rpiboot.':'rpiboot not found.','Brakuje bibliotek systemowych.':'System libraries are missing.',
'Brak pkexec/sudo.':'pkexec/sudo not found.','Brak CM na USB':'No CM on USB',
/* --- Production --- */
'Procedura produkcyjna – VX3 / VX4':'Production procedure – VX3 / VX4','Procedura produkcyjna':'Production procedure','VX3 / VX4 – testy i konfiguracja na linii':'VX3 / VX4 – tests and configuration on the line',
'1. Pakiet produkcyjny':'1. Production package','Wskaż folder pakietu…':'Select the package folder…','Folder z':'Folder with',', plikiem':', the file','i środowiskiem':'and the environment',
'(dla VX3 lub VX4). Pakietu nie dołączamy do narzędzia – wskazuje go użytkownik.':'(for VX3 or VX4). The package is not bundled with the tool – the user selects it.',
'2. Uruchom':'2. Run','▶ Start procedury':'▶ Start procedure','■ Przerwij':'■ Abort','⏎ Enter':'⏎ Enter','1 – TAK':'1 – YES','0 – NIE':'0 – NO','Wyczyść widok':'Clear view',
'Wskaż pakiet i uruchom procedurę.':'Select a package and run the procedure.','inna odpowiedź':'other answer','Wskaż folder pakietu produkcyjnego':'Select the production package folder',
'Wskaż folder pakietu.':'Select the package folder.','Brak pliku aktualizacji.':'No update file.','przygotowanie środowiska…':'preparing the environment…','zakończona':'finished','błąd / przerwana':'error / aborted',
'Przerwać procedurę?':'Abort the procedure?',
/* --- Tablet --- */
'Sterowanie tabletem':'Tablet control','Podgląd ekranu i zdalna obsługa tabletu Glamox':'Screen preview and remote control of a Glamox tablet','1. Połączenie':'1. Connection','Połącz':'Connect',
'Hasło nie jest zapisywane (tylko w pamięci na czas pracy).':'The password is not stored (kept in memory only while running).','Co zrobić na tablecie':'What to do on the tablet',
'Instrukcja przygotowania tabletu (jednorazowo)':'Tablet preparation instructions (one-time)','Sieć.':'Network.',
'Tablet i ten komputer muszą być w tej samej sieci (np.':'The tablet and this computer must be on the same network (e.g.',
'), bez izolacji klientów Wi-Fi. Adres IP tabletu: Ustawienia → Sieć, albo w panelu Glamox.':', without Wi-Fi client isolation). Tablet IP address: Settings → Network, or in the Glamox panel.',
'Aplikacja Glamox.':'Glamox app.','Musi działać na tablecie (otwarta na ekranie) – to ona udostępnia podgląd ekranu na porcie':'It must be running on the tablet (open on screen) – it provides the screen preview on port',
'. Potrzebne jest hasło administratora panelu tabletu.':'. The tablet panel administrator password is required.','Debugowanie ADB przez sieć.':'ADB debugging over the network.',
'Ustawienia → Informacje o tablecie → dotknij 7 razy „Numer kompilacji” → wróć do Ustawień → Opcje programisty → włącz':'Settings → About tablet → tap “Build number” 7 times → back to Settings → Developer options → enable',
'Debugowanie USB':'USB debugging','oraz':'and','Debugowanie ADB przez sieć':'ADB debugging over the network','(port':'(port',
'). Jeśli takiej opcji nie ma, jednorazowo podłącz tablet kablem USB do komputera i wykonaj':'). If there is no such option, connect the tablet to the computer with a USB cable once and run',
'Zgoda na komputerze.':'Computer authorization.','Przy pierwszym połączeniu na tablecie pojawi się okno „Zezwolić na debugowanie USB?” – zaznacz':'On first connection the tablet shows “Allow USB debugging?” – tick',
'Zawsze zezwalaj z tego komputera':'Always allow from this computer','i dotknij':'and tap','Zezwalaj':'Allow','Komputer.':'Computer.','Wymagany program':'Required program',
'. Podgląd ekranu działa bez niego, ale dotyk i klawisze – nie.':'. Screen preview works without it, but touch and keys do not.','Kliknij':'Click',
'. Lista kontrolna powyżej pokaże, który krok jeszcze nie działa i co poprawić.':'. The checklist above shows which step is not working yet and what to fix.',
'Nazwy pozycji w menu mogą się różnić w zależności od wersji Androida na tablecie.':'Menu item names may differ depending on the Android version on the tablet.',
'Świeży tablet – kabel USB':'Fresh tablet – USB cable','Konfiguracja nowego tabletu przez kabel (instalacja aplikacji)':'Set up a new tablet over a cable (app installation)',
'Na tablecie: Ustawienia → Informacje o tablecie → 7× „Numer kompilacji” → Opcje programisty → włącz':'On the tablet: Settings → About tablet → 7× “Build number” → Developer options → enable',
'Podłącz tablet kablem USB do komputera i zaakceptuj na tablecie „Zezwolić na debugowanie USB?” (':'Connect the tablet to the computer with a USB cable and accept “Allow USB debugging?” on the tablet (',
'Zawsze zezwalaj':'Always allow',', wybierz tablet, dodaj pliki APK (np.':', select the tablet, add APK files (e.g.',') w kolejności instalacji i kliknij':') in installation order and click',
'Skonfiguruj tablet':'Set up the tablet','+ Dodaj APK…':'+ Add APK…','włącz ADB przez sieć (port 5555) i podaj adres IP':'enable ADB over the network (port 5555) and show the IP address',
'ekran nie gaśnie na zasilaniu':'keep the screen on while powered','uruchom aplikację Glamox po instalacji':'launch the Glamox app after installation',
'Tylko włącz ADB przez sieć':'Only enable ADB over the network','Zainstaluj APK i skonfiguruj':'Install APKs and configure',
'Pliki APK nie są dołączone do narzędzia – wskaż własne. Instalacja z uprawnieniami (-g), z nadpisaniem istniejącej wersji.':'APK files are not bundled with the tool – select your own. Installed with permissions (-g), overwriting any existing version.',
'2. Sterowanie':'2. Control','◀ Wstecz':'◀ Back','⌂ Home':'⌂ Home','▭ Ostatnie':'▭ Recent','☀ Obudź':'☀ Wake','Głośniej':'Volume up','Ciszej':'Volume down',
'Kliknięcie w ekran = dotyk, przeciągnięcie = swipe, kółko myszy = przewijanie. Po kliknięciu w ekran klawiatura komputera wpisuje na tablecie (Enter, Backspace, strzałki, Tab).':'Click on the screen = tap, drag = swipe, mouse wheel = scroll. After clicking the screen, the computer keyboard types on the tablet (Enter, Backspace, arrows, Tab).',
'Ekran tabletu':'Tablet screen','Wpisz adres IP i kliknij Połącz.':'Enter the IP address and click Connect.','adres IP tabletu, np. 10.21.220.130':'tablet IP address, e.g. 10.21.220.130',
'hasło panelu Glamox':'Glamox panel password','wpisz tekst do pola na tablecie':'type text for the tablet input field','Sprawdzam połączenie…':'Checking the connection…',
'połączony:':'connected:','· brak adb – tylko podgląd':'· no adb – preview only','usuń':'remove','Wybierz plik APK':'Select an APK file',
'brak wybranych APK':'no APKs selected','czeka na zgodę na tablecie':'waiting for approval on the tablet','Panel Glamox na tablecie (port 8080)':'Glamox panel on the tablet (port 8080)',
'Logowanie do panelu Glamox':'Logging in to the Glamox panel','Sterowanie przez ADB (dotyk, klawisze)':'Control over ADB (touch, keys)',
/* --- DALI --- */
'Monitor i sterowanie magistralą DALI':'DALI bus monitor and control','Magistrala':'Bus','Skanuj':'Scan',
'„Skanuj” odpytuje adresy 0–63 poleceniem QUERY STATUS (tylko odczyt, tak jak robi to Vertex) i pokazuje znalezione urządzenia.':'“Scan” queries addresses 0–63 with QUERY STATUS (read-only, as Vertex does) and shows the devices found.',
'Cel polecenia':'Command target','Adres':'Address','Grupa':'Group','Numer':'Number','Oprawa awaryjna':'Emergency luminaire','Odczytaj stan':'Read state','Identyfikuj':'Identify',
'Polecenie':'Command','Własna ramka (HEX)':'Custom frame (HEX)','Ostatnia odpowiedź':'Last response','Wyślij zapytanie — tutaj pojawi się odpowiedź w HEX, binarnie i opisana słowami.':'Send a query — the response will appear here in HEX, binary and in words.',
'Stan oprawy awaryjnej':'Emergency luminaire state','Moje':'Mine','Pauza':'Pause','Eksport':'Export','Aby kontynuować wpisz':'To continue type','Stan połączenia z interfejsem':'Interface connection status',
'Czego szukasz?  np. function test, battery, FD, dapc…   ( / )':'What are you looking for?  e.g. function test, battery, FD, dapc…   ( / )','np. FF 90   (x2 = wyślij dwa razy)':'e.g. FF 90   (x2 = send twice)',
'Zwiń':'Collapse','Otwórz log…':'Open log…','Brak interfejsu Lunatone DALI USB':'Lunatone DALI USB interface not connected','Brak podłączonego interfejsu Lunatone DALI USB.':'No Lunatone DALI USB interface connected.','Podłącz go i uruchom narzędzie ponownie. Do tego czasu możesz wczytać zapisany log przyciskiem „Otwórz log…” (albo przeciągnąć plik na okno).':'Connect it and restart the tool. Until then you can load a saved log with “Open log…” (or drag a file onto the window).','Moje ramki i odpowiedzi':'My frames and responses','Ruch innych masterów (np. Vertex), 16-bit':'Traffic from other masters (e.g. Vertex), 16-bit','Ramki 24-bit DALI-2':'24-bit DALI-2 frames',
'filtruj dziennik…':'filter the log…','Nie znaleziono urządzeń na adresach 0–63.':'No devices found at addresses 0–63.','Skanuję…':'Scanning…','Odpytuję adresy 0–63…':'Querying addresses 0–63…',
'Brak usterek':'No faults','⚠ Brak odpowiedzi':'⚠ No response','(urządzenie nie odpowiedziało w oknie 22 ms)':'(the device did not respond within the 22 ms window)',
'Brak zdarzeń dla wybranych filtrów.':'No events for the selected filters.','Stan':'State','Tryb pracy':'Operating mode','Usterki':'Faults','Cechy':'Features','Status oprawy':'Luminaire status',
'brak odpowiedzi na odczyt stanu':'no response to the state query','✔ Inhibit aktywny (15 min) — komenda zadziałała':'✔ Inhibit active (15 min) — the command worked','✖ Bit Inhibit nie jest ustawiony':'✖ The Inhibit bit is not set',
'✔ Inhibit wyłączony':'✔ Inhibit cleared','✖ Inhibit nadal aktywny':'✖ Inhibit is still active','Naładowanie akumulatora':'Battery charge level',
'⚠ Brak odpowiedzi na zapytania DT1 — to urządzenie może nie być oprawą awaryjną.':'⚠ No response to DT1 queries — this device may not be an emergency luminaire.',
/* --- Podglad drukarki --- */
'Podgląd drukarki':'Printer camera','Kamera drukarki 3D Bambu Lab (tryb LAN)':'Bambu Lab 3D printer camera (LAN mode)','Połączenie':'Connection','Połącz':'Connect','Rozłącz':'Disconnect','adres IP drukarki, np. 10.0.6.80':'printer IP address, e.g. 10.0.6.80','kod dostępu (8 znaków z ekranu drukarki)':'access code (8 characters from the printer screen)','numer seryjny drukarki (status i sterowanie)':'printer serial number (status and control)','Model: wykryj automatycznie':'Model: detect automatically','P1P / P1S / A1 / A1 mini':'P1P / P1S / A1 / A1 mini','X1 / X1C / X1E / P2S (wymaga ffmpeg)':'X1 / X1C / X1E / P2S (requires ffmpeg)',' zapamiętaj kod dostępu na tym komputerze (plik tylko dla użytkownika)':' remember the access code on this computer (user-only file)','Status druku':'Print status','Podaj numer seryjny, żeby zobaczyć status druku.':'Enter the serial number to see the print status.','Czekam na dane z drukarki…':'Waiting for data from the printer…','brak numeru seryjnego':'no serial number','MQTT połączony':'MQTT connected','błąd MQTT':'MQTT error','bezczynna':'idle','drukuje':'printing','wstrzymana':'paused','zakończono':'finished','błąd druku':'print error','przygotowanie':'preparing','Postęp':'Progress','Warstwa':'Layer','Pozostało':'Remaining','Dysza':'Nozzle','Stół':'Bed','Komora':'Chamber','Ostrzeżenia HMS':'HMS warnings','Sterowanie':'Control','⏸ Pauza':'⏸ Pause','▶ Wznów':'▶ Resume','⏹ Stop':'⏹ Stop','💡 Światło komory':'💡 Chamber light','💡 Włącz światło komory':'💡 Turn chamber light on','💡 Wyłącz światło komory':'💡 Turn chamber light off','Wysłano polecenie.':'Command sent.','Obraz':'Image','📷 Zapisz zdjęcie':'📷 Save photo','Wypełnij okno':'Fill window','⛶ Pełny ekran':'⛶ Full screen','Przygotowanie drukarki':'Printer setup','Instrukcja (jednorazowo)':'Instructions (one-time)','Kamera':'Camera','Wpisz adres IP i kod dostępu, potem kliknij Połącz.':'Enter the IP address and access code, then click Connect.','brak nowych klatek':'no new frames','Sprawdzam połączenie…':'Checking the connection…','łączenie…':'connecting…','połączony':'connected','Drukarka i komputer w tej samej sieci, bez izolacji klientów Wi-Fi. Adres IP: ekran drukarki → Ustawienia → WLAN.':'The printer and this computer must be on the same network, without Wi-Fi client isolation. IP address: printer screen → Settings → WLAN.','Ustawienia → WLAN (lub Ogólne) → włącz ':'Settings → WLAN (or General) → turn on ','Modele X1: włącz też ':'X1 models: also turn on ','Podgląd na żywo w trybie LAN':'LAN Mode Liveview','Wymagany ':'Required: ','Kliknij ':'Click ','Lista kontrolna pokaże, co jeszcze nie działa.':'The checklist will show what is still not working.','Z Bambu Studio nie można równolegle korzystać z tej samej kamery P1/A1 – drukarka obsługuje ograniczoną liczbę połączeń.':'The same P1/A1 camera cannot be used by Bambu Studio at the same time – the printer supports a limited number of connections.','Numer seryjny.':'Serial number.','Sieć.':'Network.','Tryb LAN.':'LAN mode.','Kamera.':'Camera.','X1.':'X1.',
/* --- przycisk aktualizacji --- */
'⟳ Aktualizuj':'⟳ Update','⟳ Nowa wersja – aktualizuj':'⟳ New version – update','Pobieram…':'Downloading…','Zaktualizowano – zamknij i otwórz to narzędzie ponownie':'Updated – close and reopen this tool'
};
const PH=[[/^(\d+) poleceń$/,'$1 commands'],[/Awaryjne/g,'Emergency'],[/Żarówki/g,'Lamps'],[/Konwertery DC/g,'DC converters'],[/Kolor \/ CCT/g,'Colour / CCT'],
 [/Adresowanie i specjalne/g,'Addressing and special'],[/Konfiguracja/g,'Configuration'],[/Sterowanie/g,'Control'],[/Testy i tryby/g,'Tests and modes'],[/Zapytania/g,'Queries'],
 [/^Adres (\d+)$/,'Address $1'],[/^Pojedyncze urządzenie \(short address 0–63\)\.$/,'Single device (short address 0–63).'],[/^bajt adresu /,'address byte '],
 [/^Brak poleceń pasujących do „(.*)”\.$/,'No commands matching “$1”.'],[/^Short (\d+) · typ nieznany$/,'Short $1 · unknown type']];
let lang='pl';
function tr(s){ const t=s.trim(); if(!t) return s; const e=EN[t]; if(e!==undefined) return s.replace(t,e); let o=t; for(const [re,r] of PH) o=o.replace(re,r); return o===t?s:s.replace(t,o); }
function trNode(n){
  if(n.nodeType===3){ const p=n.parentNode&&n.parentNode.nodeName; if(p==='SCRIPT'||p==='STYLE') return; const v=tr(n.nodeValue); if(v!==n.nodeValue) n.nodeValue=v; }
  else if(n.nodeType===1){ for(const a of ['placeholder','title','aria-label']){ const v=n.getAttribute&&n.getAttribute(a); if(v){ const t=tr(v); if(t!==v) n.setAttribute(a,t); } } }
}
function trTree(root){
  trNode(root); if(root.nodeType!==1&&root.nodeType!==9&&root.nodeType!==11) return;
  const w=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT); let n; while((n=w.nextNode())) trNode(n);
}
function startEN(){
  document.documentElement.lang='en'; document.title=tr(document.title); trTree(document.body);
  new MutationObserver(ms=>{ for(const m of ms){ if(m.type==='childList') m.addedNodes.forEach(n=>trTree(n)); else trNode(m.target); } })
   .observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['placeholder','title','aria-label']});
}
const LIGHT=`:root{--on-accent:#1b1208}
:root[data-accent=blue]{--orange:#67d4e8}:root[data-accent=green]{--orange:#a6d87a}:root[data-accent=yellow]{--orange:#f2d479}:root[data-accent=white]{--orange:#f1f3f8}
:root polygon[stroke="#fa9549"],:root path[stroke="#fa9549"],:root circle[stroke="#fa9549"]{stroke:var(--orange)}:root path[fill="#fa9549"],:root circle[fill="#fa9549"]{fill:var(--orange)}
:root[data-theme=light]{--bg:#f3f4f8;--panel:#ffffff;--panel2:#eef0f5;--line:#d9dce6;--line2:#c3c8d6;--text:#1b1e28;--muted:#5d6377;--green:#13804a;--red:#c42b2b;--yellow:#8f5f00;--blue:#1a68c9;--orange:#cf5f0c;--on-accent:#fff;color-scheme:light}
:root[data-theme=light][data-accent=blue]{--orange:#0d8aa8}:root[data-theme=light][data-accent=green]{--orange:#5c9a2e}:root[data-theme=light][data-accent=yellow]{--orange:#a07c10}:root[data-theme=light][data-accent=white]{--orange:#3a4152}
:root[data-theme=light] details ol{color:var(--text)!important}:root[data-theme=light] .log,:root[data-theme=light] .ents,:root[data-theme=light] pre{background:var(--panel2)!important}
:root[data-theme=light] polygon[fill="#1e212c"]{fill:#fff3e8}:root[data-theme=light] [stroke="#fbfbfc"]{stroke:#1b1e28}
input[type=checkbox]{accent-color:var(--orange)}`;
window.krwApplyAccent=function(a){const r=document.documentElement;
  if(/^#[0-9a-f]{6}$/i.test(a||'')){const n=parseInt(a.slice(1),16),l=(0.299*(n>>16)+0.587*((n>>8)&255)+0.114*(n&255))/255;
    r.style.setProperty('--orange',a);r.style.setProperty('--on-accent',l>0.58?'#1b1208':'#ffffff');r.dataset.accent='custom';}
  else{r.style.removeProperty('--orange');r.style.removeProperty('--on-accent');r.dataset.accent=a||'orange';}};
window.krwColorChart=function(cur,done){
  const pl=(document.documentElement.lang||'pl')!=='en',T=pl?{t:'Wybierz kolor akcentu',h:'Kliknij lub przeciągnij po wykresie: poziomo odcień, pionowo jasność',s:'Nasycenie',ok:'Zapisz',no:'Anuluj'}:{t:'Pick the accent colour',h:'Click or drag on the chart: hue across, lightness down',s:'Saturation',ok:'Save',no:'Cancel'};
  const h2x=(h,s,l)=>{s/=100;l/=100;const k=n=>(n+h/30)%12,a=s*Math.min(l,1-l),f=n=>l-a*Math.max(-1,Math.min(k(n)-3,Math.min(9-k(n),1)));return[f(0),f(8),f(4)].map(v=>Math.round(v*255));};
  const hex=(h,s,l)=>'#'+h2x(h,s,l).map(v=>v.toString(16).padStart(2,'0')).join('');
  const x2h=c=>{const n=parseInt(c.slice(1),16),r=(n>>16)/255,g=((n>>8)&255)/255,b=(n&255)/255,M=Math.max(r,g,b),m=Math.min(r,g,b),d=M-m,l=(M+m)/2;let h=0;if(d){h=M===r?((g-b)/d)%6:M===g?(b-r)/d+2:(r-g)/d+4;h=(h*60+360)%360;}return{h,s:d?d/(1-Math.abs(2*l-1))*100:0,l:l*100};};
  let st=/^#[0-9a-f]{6}$/i.test(cur||'')?x2h(cur):{h:28,s:90,l:62};
  const LMIN=12,LMAX=92,W=320,H=180,ov=document.createElement('div');ov.className='krw-chart';
  ov.style.cssText='position:fixed;inset:0;z-index:10050;background:rgba(0,0,0,.55);display:flex;align-items:center;justify-content:center;font:13px/1.4 system-ui,sans-serif';
  ov.innerHTML=`<div style="background:var(--panel,#1e212c);color:var(--text,#fbfbfc);border:1px solid var(--line2,#444);border-radius:12px;padding:16px;box-shadow:0 12px 36px rgba(0,0,0,.5);width:${W+32}px"><b>${T.t}</b><div style="color:var(--muted,#9aa0b4);font-size:12px;margin:2px 0 10px">${T.h}</div>
   <div id="kc-w" style="position:relative;width:${W}px;height:${H}px;cursor:crosshair;touch-action:none;border-radius:8px;overflow:hidden;box-shadow:0 0 0 1px var(--line2,#444)"><canvas id="kc-c" width="${W}" height="${H}"></canvas><i id="kc-m" style="position:absolute;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 0 1.5px #000;pointer-events:none"></i></div>
   <div style="display:flex;align-items:center;gap:10px;margin-top:10px"><span style="color:var(--muted,#9aa0b4)">${T.s}</span><input id="kc-s" type="range" min="0" max="100" style="flex:1;accent-color:var(--orange,#fa9549)"><i id="kc-p" style="width:26px;height:26px;border-radius:50%;box-shadow:0 0 0 1px var(--line2,#444)"></i><code id="kc-x" style="min-width:62px"></code></div>
   <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:14px"><button id="kc-no" style="padding:6px 14px;border-radius:8px;border:1px solid var(--line2,#444);background:var(--panel2,#262a38);color:inherit;cursor:pointer;font:inherit">${T.no}</button><button id="kc-ok" style="padding:6px 14px;border-radius:8px;border:1px solid var(--orange,#fa9549);background:var(--orange,#fa9549);color:var(--on-accent,#1b1208);cursor:pointer;font:inherit;font-weight:600">${T.ok}</button></div></div>`;
  document.body.appendChild(ov);
  const cv=ov.querySelector('#kc-c'),cx=cv.getContext('2d'),mk=ov.querySelector('#kc-m'),sl=ov.querySelector('#kc-s'),pv=ov.querySelector('#kc-p'),tx=ov.querySelector('#kc-x');
  const lOf=y=>LMAX-(y/(H-1))*(LMAX-LMIN);
  function draw(){const im=cx.createImageData(W,H);for(let y=0;y<H;y++){const l=lOf(y);for(let x=0;x<W;x++){const c=h2x(x/(W-1)*360,st.s,l),i=(y*W+x)*4;im.data[i]=c[0];im.data[i+1]=c[1];im.data[i+2]=c[2];im.data[i+3]=255;}}cx.putImageData(im,0,0);}
  function upd(live){const c=hex(st.h,st.s,st.l);mk.style.left=(st.h/360*(W-1))+'px';mk.style.top=((LMAX-st.l)/(LMAX-LMIN)*(H-1))+'px';pv.style.background=c;tx.textContent=c;sl.value=Math.round(st.s);if(live)window.krwApplyAccent(c);}
  sl.value=Math.round(st.s);draw();upd(false);
  const pick=e=>{const r=cv.getBoundingClientRect();st.h=Math.max(0,Math.min(360,(e.clientX-r.left)/r.width*360));st.l=Math.max(LMIN,Math.min(LMAX,LMAX-((e.clientY-r.top)/r.height)*(LMAX-LMIN)));upd(true);};
  const w=ov.querySelector('#kc-w');let dn=false;w.onpointerdown=e=>{dn=true;w.setPointerCapture(e.pointerId);pick(e);};w.onpointermove=e=>{if(dn)pick(e);};w.onpointerup=()=>dn=false;
  sl.oninput=()=>{st.s=+sl.value;draw();upd(true);};
  const kd=e=>{if(e.key==='Escape')cancel();};document.addEventListener('keydown',kd);
  const end=()=>{document.removeEventListener('keydown',kd);ov.remove();};
  const cancel=()=>{window.krwApplyAccent(cur);end();};
  ov.querySelector('#kc-no').onclick=cancel;ov.onclick=e=>{if(e.target===ov)cancel();};
  ov.querySelector('#kc-ok').onclick=()=>{const c=hex(st.h,st.s,st.l);end();done(c);};
};
async function init(){
  let ui={};
  try{ const r=await fetch('/api/ui',{method:'POST',headers:{'X-Token':TKN,'Content-Type':'application/json'},body:'{}'}); if(r.ok) ui=await r.json(); }catch(e){}
  const st=document.createElement('style'); st.textContent=LIGHT; document.head.appendChild(st);
  document.documentElement.dataset.theme=ui.theme==='light'?'light':'dark'; window.krwApplyAccent(ui.accent); window.UI_THEME=document.documentElement.dataset.theme;
  window.dispatchEvent(new Event('uitheme'));
  lang=ui.lang==='en'?'en':'pl'; if(lang==='en') startEN();
}
init();
})();
