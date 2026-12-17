#!/usr/bin/env python3
"""DALI Tool - lokalny serwer + okno w przegladarce (Lunatone DALI USB).

Uruchomienie recznie:  python3 dali_server.py [--sim] [--port 8791]
Normalnie startuje go dali-tool-gui.sh (ikona na pasku) i otwiera okno aplikacji.

Bezpieczenstwo: nasluchuje tylko na 127.0.0.1, wymaga tokenu (wstrzykiwanego do strony),
sprawdza naglowek Host; komendy zmieniajace stan oprawy wymagaja potwierdzenia po stronie serwera.
"""
import argparse
import datetime
import http.server
import json
import os
import queue
import secrets
import socketserver
import sys
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dali_hid import DaliUSB, parse  # noqa: E402
import dali_tui as T  # noqa: E402  (tabele komend i dekodery wspolne z wersja terminalowa)
from dali_tables import DT_CMDS, DT_TITLES  # noqa: E402

WEB = os.path.join(HERE, "web")
TOKEN = secrets.token_urlsafe(24)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import updater
except ImportError:  # samodzielna paczka: bez aktualizacji
    updater = None

# ----------------------------------------------------------------------------
# Katalog komend (jedno zrodlo prawdy dla UI i dla kontroli bezpieczenstwa)
# cat: C sterowanie | Q zapytanie | T test/akcja awaryjna | ! konfiguracja/adresowanie
# ----------------------------------------------------------------------------
EMERG_ACTIONS = {0xE0, 0xE1, 0xE2, 0xE3, 0xE4, 0xE5, 0xF0}
WARN = {
    (1, 0xE0): "REST wylacza lampe awaryjna przy zaniku zasilania sieciowego (tryb spoczynku).",
    (1, 0xE1): "INHIBIT blokuje przejscie w tryb awaryjny na 15 minut. Swiatlo sie NIE zmieni - efekt widac w bicie Inhibit w stanie oprawy (narzedzie sprawdzi to po wyslaniu).",
    (1, 0xE2): "Anuluje timer inhibit; oprawa wraca do normalnej pracy.",
    (1, 0xE3): "Function test: oprawa na krotko przejdzie w tryb awaryjny (praca z akumulatora, zapali lampe awaryjna).",
    (1, 0xE4): "Duration test: rozladuje akumulator przez caly czas znamionowy (np. 1-3 h). W tym czasie oprawa nie bedzie gotowa awaryjnie.",
    (1, 0xE5): "Przerywa trwajacy test (function lub duration).",
    (1, 0xF0): "Identyfikacja: oprawa zacznie migac/sygnalizowac, zeby ja rozpoznac.",
}


def build_catalog():
    cat = []

    def add(**k):
        k["id"] = f"c{len(cat)}"
        cat.append(k)

    for label, kind, code, c, param in T.CMDS:
        if kind in ("dtq", "dt8cct"):
            continue
        group = {"C": "Sterowanie", "Q": "Zapytania", "!": "Konfiguracja"}[c]
        if kind == "special":
            group = "Adresowanie i specjalne"
        add(dt=0, group=group, label=label, cat=c, kind=kind, code=code,
            param=param and {"name": param[0], "min": param[1], "max": param[2]})
    for dt in sorted(DT_CMDS):
        for code, (name, twice, query) in sorted(DT_CMDS[dt].items()):
            if query:
                c, group = "Q", "Zapytania"
            elif dt == 1 and code in EMERG_ACTIONS:
                c, group = "T", "Testy i tryby"
            else:
                c, group = "!", "Konfiguracja"
            param = {"name": "DTR0", "min": 0, "max": 255} if name.startswith("STORE") else None
            add(dt=dt, group=group, label=name, cat=c, kind="dtcmd", code=code, twice=twice, param=param,
                warn=WARN.get((dt, code)))
        if dt == 8:
            add(dt=8, group="Konfiguracja", label="USTAW CCT (makro)", cat="!", kind="dt8cct", code=0,
                param={"name": "Kelwiny", "min": 1000, "max": 20000},
                warn="Makro: DTR0/DTR1 = mirek, ENABLE DT8 + SET TEMPORARY COLOUR TEMPERATURE, ENABLE DT8 + ACTIVATE.")
    return cat


CATALOG = build_catalog()
BY_ID = {c["id"]: c for c in CATALOG}


def addr_byte(target, s_bit):
    k, n = target.get("type", "B"), int(target.get("n", 0))
    base = {"B": 0xFE, "U": 0xFC, "S": (n & 63) << 1, "G": 0x80 | ((n & 15) << 1)}[k]
    return base | s_bit


def frame(ad, cm, twice=None):
    return {"ad": ad, "cm": cm, "twice": T.needs_twice(ad, cm) if twice is None else twice}


def frames_for(cmd, target, val):
    k = cmd["kind"]
    if k == "dapc":
        return [frame(addr_byte(target, 0), val)]
    if k == "special":
        return [frame(cmd["code"], val)]
    if k == "cmd":
        return [frame(addr_byte(target, 1), cmd["code"] + (val if cmd.get("param") else 0))]
    if k == "dtcmd":
        out = []
        if cmd.get("param"):
            out.append(frame(0xA3, val))
        out += [frame(0xC1, cmd["dt"]), frame(addr_byte(target, 1), cmd["code"], bool(cmd.get("twice")))]
        return out
    if k == "dt8cct":
        mirek = round(1_000_000 / val)
        a = addr_byte(target, 1)
        return [frame(0xA3, mirek & 0xFF), frame(0xC3, mirek >> 8),
                frame(0xC1, 8), frame(a, 0xE7), frame(0xC1, 8), frame(a, 0xE2)]
    raise ValueError(k)


def describe16(ad, cm, dt):
    """(tekst, nowy kontekst dt, czy zapytanie)."""
    addressed = ad < 0xA0 or ad >= 0xFC
    text = T.decode(ad, cm, dt)
    q = False
    if addressed and ad & 1:
        q = DT_CMDS.get(dt, {}).get(cm, ("", 0, False))[2] if (dt is not None and cm >= 0xE0) else cm >= 0x90
    elif ad in (0xA9, 0xB9, 0xBB, 0xC7):
        q = True
    new = cm if ad == 0xC1 else (None if addressed else dt)
    return text, new, q


def hexs(data):
    return " ".join(f"{b:02X}" for b in data)


def bins(data):
    return " ".join(f"{b:08b}" for b in data)


# ----------------------------------------------------------------------------
# Interpretacja odpowiedzi
# ----------------------------------------------------------------------------
BITMAPS = {
    (0, 0x90): ("Status oprawy", [("Awaria oprawy", "bad"), ("Awaria lampy", "bad"), ("Lampa swieci", "ok"),
                                  ("Blad limitu", "warn"), ("Fade w toku", "info"), ("Stan reset", "info"),
                                  ("Brak adresu krotkiego", "warn"), ("Zanik zasilania", "warn")]),
    (1, 0xFD): ("Stan awaryjny", [("Inhibit", "warn"), ("Function test: wynik wazny", "info"),
                                  ("Duration test: wynik wazny", "info"), ("Akumulator naladowany", "ok"),
                                  ("Function test oczekuje", "info"), ("Duration test oczekuje", "info"),
                                  ("Identyfikacja aktywna", "info"), ("Physical selection", "info")]),
    (1, 0xFA): ("Tryb pracy", [("Rest", "info"), ("Normal", "ok"), ("Emergency", "warn"),
                               ("Extended emergency", "warn"), ("Function test w toku", "info"),
                               ("Duration test w toku", "info"), ("Hardwired inhibit", "warn"),
                               ("Hardwired switch ON", "info")]),
    (1, 0xFC): ("Usterki", [("Awaria obwodu", "bad"), ("Za krotki czas pracy akumulatora", "bad"),
                            ("Awaria akumulatora", "bad"), ("Awaria lampy awaryjnej", "bad"),
                            ("Function test: przekroczony termin", "bad"), ("Duration test: przekroczony termin", "bad"),
                            ("Function test niezaliczony", "bad"), ("Duration test niezaliczony", "bad")]),
    (1, 0xFB): ("Cechy", [("Zintegrowane sterowanie awaryjne", "info"), ("Maintained", "info"),
                          ("Switched maintained", "info"), ("Auto-test", "info"),
                          ("Regulowany poziom awaryjny", "info"), ("Hardwired inhibit", "info"),
                          ("Physical selection", "info"), ("Re-light w rest mode", "info")]),
}
YESNO = {0x91, 0x92, 0x93, 0x94, 0x95, 0x96, 0x9B, 0xAA}
LEVELS = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0x9A}


def level_text(v):
    return "MASK (nieznany)" if v == 255 else f"{v}/254  ({T.level_pct(v)})"


def interpret(dt, cm, v):
    """Zwraca dict opisujacy odpowiedz v na zapytanie cm (w kontekscie typu dt)."""
    r = {"value": v, "hex": f"{v:02X}", "bin": f"{v:08b}", "dec": v, "title": "", "text": "", "chips": None}
    key = (dt or 0, cm)
    if key in BITMAPS:
        title, bits = BITMAPS[key]
        r["title"] = title
        r["chips"] = [{"label": lab, "on": bool(v >> i & 1), "kind": kind} for i, (lab, kind) in enumerate(bits)]
        on = [lab for i, (lab, _) in enumerate(bits) if v >> i & 1]
        r["text"] = ", ".join(on) if on else "(brak ustawionych bitow)"
        return r
    if dt == 1:
        if cm == 0xF1:
            r["title"], r["text"] = "Naladowanie akumulatora", "nieznane (MASK)" if v == 255 else f"{v / 254 * 100:.0f}%  ({v}/254)"
        elif cm in (0xF6, 0xF7, 0xF8):
            r["title"], r["text"] = "Poziom awaryjny", level_text(v)
        elif cm == 0xF9:
            r["title"], r["text"] = "Znamionowy czas pracy", ">= 510 min" if v == 255 else f"{v * 2} min"
        elif cm == 0xF3:
            r["title"], r["text"] = "Wynik duration testu", ">= 510 min" if v == 255 else f"{v * 2} min"
        elif cm == 0xF4:
            r["title"], r["text"] = "Czas lampy na akumulatorze", ">= 255 h" if v == 255 else f"{v} h"
        elif cm == 0xF5:
            r["title"], r["text"] = "Laczny czas pracy lampy", ">= 1016 h" if v == 255 else f"{v * 4} h"
        elif cm == 0xFF:
            r["title"], r["text"] = "Wersja rozszerzona", str(v)
        return r
    if cm == 0x99:
        r["title"] = "Typ urzadzenia"
        r["text"] = "wiele typow - zapytaj o nastepny" if v == 255 else DT_TITLES.get(v, f"DT{v}")
    elif cm == 0xA7:
        r["title"] = "Nastepny typ"
        r["text"] = "brak wiecej" if v == 254 else DT_TITLES.get(v, f"DT{v}")
    elif cm in LEVELS:
        r["title"], r["text"] = "Poziom", level_text(v)
    elif cm in YESNO:
        r["title"], r["text"] = "Odpowiedz", "TAK" if v == 255 else f"{v}"
    elif cm == 0x97:
        r["title"], r["text"] = "Wersja", f"{v >> 2}.{v & 3}"
    return r


# ----------------------------------------------------------------------------
# Urzadzenia: prawdziwe (DaliUSB) i symulator
# ----------------------------------------------------------------------------
class NoDevice:
    """Brak interfejsu Lunatone DALI USB: okno i tak sie otwiera i pokazuje powod (zamiast cichego zamkniecia serwera)."""
    path = "brak interfejsu"

    def __init__(self, reason):
        self.reason = reason

    def read_event(self, timeout=0.5):
        raise RuntimeError(self.reason + " Podlacz interfejs i uruchom narzedzie ponownie.")

    def send16(self, ad, cm):
        raise RuntimeError(self.reason)

    def close(self):
        pass


class SimDevice:
    """Symulator oprawy awaryjnej DT1 pod short 0 + ruch 'Vertexa' (do rozwoju bez sprzetu)."""
    path = "SIMULATOR"
    DT0 = {0x90: 0x84, 0xA0: 0xFE, 0xA1: 0xFE, 0xA2: 0x55, 0x99: 0x01, 0x91: 0xFF, 0xA7: 0xFE, 0x97: 0x08}
    DT1 = {0xFD: 0x0A, 0xFA: 0x02, 0xFC: 0x00, 0xFB: 0x0B, 0xF1: 0xFE, 0xF9: 0x3C, 0xF3: 0x2D,
           0xF4: 0x05, 0xF5: 0x1E, 0xF6: 0xFE, 0xF7: 0x55, 0xF8: 0xFE, 0xFF: 0x01}

    def __init__(self):
        self.q = queue.Queue()
        self._sn = 0
        self.dt = None
        threading.Thread(target=self._vertex, daemon=True).start()

    @staticmethod
    def _raw(dr, ty, ad=0, cm=0, sn=0, ec=0):
        return bytes([dr, ty, 0, ec, ad, cm, 0, 0, sn]) + bytes(55)

    def _put(self, raw, delay=0.0):
        if delay:
            time.sleep(delay)
        self.q.put(parse(raw))

    def _vertex(self):
        while True:
            time.sleep(4)
            for n in (0, 1, 2):
                self._put(self._raw(0x11, 0x73, (n << 1) | 1, 0x90))
                if n == 0:
                    self._put(self._raw(0x11, 0x72, 0, 0x84))
                self._put(self._raw(0x11, 0x76, 0xFE, 0x30, 0, ec=(n << 1) | 1))
                time.sleep(0.06)

    def read_event(self, timeout=0.5):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def send16(self, ad, cm):
        self._sn = self._sn % 255 + 1
        sn = self._sn
        _, new_dt, is_q = describe16(ad, cm, self.dt)
        ctx = self.dt
        self.dt = new_dt
        threading.Thread(target=self._answer, args=(ad, cm, sn, ctx, is_q), daemon=True).start()
        return sn

    def _answer(self, ad, cm, sn, ctx, is_q):
        self._put(self._raw(0x12, 0x73, ad, cm, sn), 0.015)
        if not is_q:
            return
        table = self.DT1 if ctx == 1 else self.DT0
        if ad == 0x01 and cm in table:
            self._put(self._raw(0x12, 0x72, 0, table[cm], sn), 0.015)
        else:
            self._put(self._raw(0x12, 0x71, ad, cm, sn), 0.015)

    def close(self):
        pass


class Waiter:
    def __init__(self, expects):
        self.expects, self.ev, self.value, self.done = expects, threading.Event(), None, False


class Bus:
    MAX_EVENTS = 6000

    def __init__(self, dev):
        self.dev = dev
        self.lock = threading.Lock()
        self.send_lock = threading.RLock()
        self.events, self.base = [], 1          # id pierwszego zdarzenia na liscie
        self.sent, self.waiters = {}, {}
        self.bus_dt = None                       # kontekst ENABLE DEVICE TYPE dla ruchu innych masterow
        self.last_bus_cmd = None
        self.error = None
        self.last_poll = time.time()
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        self.logf = open(os.path.join(HERE, "logs", datetime.datetime.now().strftime("web-%Y%m%d.log")), "a", buffering=1)
        self.emit("info", time.time(), None, f"Start: {dev.path}")
        threading.Thread(target=self._reader, daemon=True).start()

    # --- zdarzenia
    def emit(self, kind, ts, data, text, **extra):
        with self.lock:
            ev = {"id": self.base + len(self.events), "t": int(ts * 1000), "kind": kind,
                  "hex": hexs(data) if data else "", "bin": bins(data) if data else "", "text": text, **extra}
            self.events.append(ev)
            if len(self.events) > self.MAX_EVENTS:
                drop = len(self.events) - self.MAX_EVENTS
                del self.events[:drop]
                self.base += drop
        stamp = datetime.datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3]
        self.logf.write(f"{stamp} {kind:7s} {ev['hex']:9s} {text}\n")
        return ev

    def events_since(self, since):
        with self.lock:
            start = max(0, since + 1 - self.base)
            return list(self.events[start:]), self.base + len(self.events) - 1

    # --- odczyt
    def _reader(self):
        while True:
            try:
                ev = self.dev.read_event(0.2)
            except Exception as e:  # urzadzenie odpiete
                self.error = str(e)
                self.emit("err", time.time(), None, f"Blad urzadzenia: {e}")
                return
            if ev:
                try:
                    self._handle(ev)
                except Exception as e:  # nie zabijaj watku odczytu
                    self.emit("err", time.time(), None, f"Blad obslugi zdarzenia: {e}")

    def _handle(self, ev):
        raw = ev.raw
        if ev.kind == "fwd":
            text, self.bus_dt, q = describe16(ev.ad, ev.cm, self.bus_dt)
            if ev.ad & 1 and (ev.ad < 0xA0 or ev.ad >= 0xFC):
                self.last_bus_cmd = (ev.cm, self.bus_dt, ev.ts, q)
            self.emit("bus", ev.ts, [ev.ad, ev.cm], text)
        elif ev.kind == "fwd24":
            b = list(raw[3:6])
            self.emit("bus24", ev.ts, b, T.decode24(*b))
        elif ev.kind == "bwd":
            if raw[0] == 0x12:
                sn = raw[8]
                info = self.sent.pop(sn, None)
                w = self.waiters.get(sn)
                if w:
                    w.value, w.done = ev.cm, True
                    w.ev.set()
                if info and info.get("quiet"):
                    return
                r = interpret(info["dt"] if info else None, info["cm"] if info else 0, ev.cm)
                self.emit("rx", ev.ts, [ev.cm], r["text"] or "odpowiedz", resp=r, to=info["text"] if info else "",
                          batch=bool(info and info.get("batch")))
            else:
                ctx = self.last_bus_cmd
                r = interpret(None, 0, ev.cm)
                text = ""
                if ctx and ev.ts - ctx[2] < 1.0:
                    r = interpret(ctx[1], ctx[0], ev.cm)
                    text = r["text"]
                self.emit("busrx", ev.ts, [ev.cm], text, resp=r)
        elif ev.kind in ("tx_noresp", "tx_done"):
            sn = raw[8]
            w = self.waiters.get(sn)
            info = self.sent.get(sn)
            if ev.kind == "tx_noresp":
                self.sent.pop(sn, None)
                if w:
                    w.value, w.done = None, True
                    w.ev.set()
                if info and info["expects"] and not info.get("quiet"):
                    self.emit("noresp", ev.ts, None, "brak odpowiedzi", to=info["text"], batch=bool(info.get("batch")))
            elif w and not w.expects:
                w.done = True
                w.ev.set()

    # --- nadawanie
    def run_sequence(self, frames, quiet=False, batch=False):
        """Wysyla liste ramek; czeka na odpowiedz kazdej. Zwraca liste wynikow."""
        results, dt = [], None
        with self.send_lock:
            for i, f in enumerate(frames):
                ad, cm = f["ad"], f["cm"]
                text, new_dt, q = describe16(ad, cm, dt)
                for rep in range(2 if f.get("twice") else 1):
                    w = Waiter(q)
                    now = time.time()
                    sn = self.dev.send16(ad, cm)
                    self.waiters[sn] = w
                    self.sent[sn] = {"ad": ad, "cm": cm, "dt": dt, "expects": q, "text": text, "quiet": quiet, "batch": batch}
                    if not quiet:
                        self.emit("tx", now, [ad, cm], text + ("  (2x)" if f.get("twice") and rep == 0 else ""))
                    w.ev.wait(0.6)
                    self.waiters.pop(sn, None)
                    results.append({"ad": ad, "cm": cm, "response": w.value if w.done else None,
                                    "timeout": not w.done, "query": q, "dt": dt})
                    if f.get("twice") and rep == 0:
                        time.sleep(0.03)
                dt = new_dt
                if i < len(frames) - 1:
                    time.sleep(0.03)
        return results

    def query(self, short, cm, dt=None, quiet=False, batch=False):
        """Pojedyncze zapytanie do short; zwraca wartosc odpowiedzi albo None."""
        a = ((short & 63) << 1) | 1
        frames = ([frame(0xC1, dt)] if dt is not None else []) + [frame(a, cm)]
        return self.run_sequence(frames, quiet=quiet, batch=batch)[-1]["response"]

    def scan(self):
        found = []
        for n in range(64):
            v = self.query(n, 0x90, quiet=True)
            if v is None:
                continue
            types = []
            t = self.query(n, 0x99, quiet=True)
            if t == 255:                      # wiele typow: pytaj o kolejne az do 254
                for _ in range(6):
                    t2 = self.query(n, 0xA7, quiet=True)
                    if t2 is None or t2 == 254:
                        break
                    types.append(t2)
            elif t is not None:
                types.append(t)
            lvl = self.query(n, 0xA0, quiet=True)
            found.append({"short": n, "status": interpret(None, 0x90, v), "level": lvl, "types": types,
                          "type_names": [DT_TITLES.get(t, f"DT{t}") for t in types]})
        self.emit("info", time.time(), None, f"Skan magistrali: znaleziono {len(found)} urzadzen: "
                  + (", ".join(f"short {d['short']}" for d in found) or "brak"))
        return found

    def readback(self, shorts):
        """Odczyt stanu (FD) i trybu (FA) po komendzie - potwierdzenie skutku."""
        out = []
        time.sleep(0.25)
        for n in shorts[:8]:
            st = self.query(n, 0xFD, 1, batch=True)
            md = self.query(n, 0xFA, 1, batch=True)
            out.append({"short": n, "state": None if st is None else interpret(1, 0xFD, st),
                        "mode": None if md is None else interpret(1, 0xFA, md)})
        return out

    def emergency_status(self, short):
        plan = [("type", 0x99, None), ("status", 0x90, None), ("level", 0xA0, None),
                ("mode", 0xFA, 1), ("state", 0xFD, 1), ("failure", 0xFC, 1), ("features", 0xFB, 1),
                ("battery", 0xF1, 1), ("rated", 0xF9, 1), ("test_result", 0xF3, 1),
                ("lamp_emergency_h", 0xF4, 1), ("lamp_total", 0xF5, 1), ("emergency_level", 0xF6, 1)]
        out = {}
        for name, cm, dt in plan:
            v = self.query(short, cm, dt, batch=True)
            out[name] = None if v is None else interpret(dt, cm, v)
        self.emit("info", time.time(), None, f"Odczyt stanu awaryjnego: short {short}")
        return out


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
BUS = None
STATIC = {"/i18n.js": ("../../i18n.js", "application/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"), "/app.js": ("app.js", "application/javascript; charset=utf-8"),
          "/icon.svg": ("icon.svg", "image/svg+xml")}


def parse_raw(s):
    parts = s.lower().replace(",", " ").split()
    twice = False
    if parts and parts[-1] in ("x2", "2x"):
        twice, parts = True, parts[:-1]
    if len(parts) == 1 and len(parts[0]) == 4:
        parts = [parts[0][:2], parts[0][2:]]
    if len(parts) != 2:
        raise ValueError("Podaj dwa bajty hex, np. FF 90")
    ad, cm = int(parts[0], 16), int(parts[1], 16)
    if not (0 <= ad <= 255 and 0 <= cm <= 255):
        raise ValueError("Bajt poza zakresem")
    return [frame(ad, cm, True if twice else None)]


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "DALITool"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _guard(self):
        if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            self._send(403, {"error": "host"})
            return False
        return True

    def _auth(self):
        if not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            self._send(401, {"error": "token"})
            return False
        return True

    def do_GET(self):
        if not self._guard():
            return
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            html = open(os.path.join(WEB, "index.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
            return self._send(200, html, "text/html; charset=utf-8")
        if u.path in STATIC:
            name, ctype = STATIC[u.path]
            return self._send(200, open(os.path.join(WEB, name), "rb").read(), ctype)
        if u.path == "/api/health":
            return self._send(200, {"ok": True})
        if u.path == "/appmenu.js":
            return self._send(200, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "appmenu.js"), "rb").read(), "application/javascript")
        if not self._auth():
            return
        if u.path.startswith("/api/app/"):
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
            import appapi
            r = appapi.handle("GET", u.path, {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}, {})
            if r: return self._send(*r)
        if u.path == "/api/catalog":
            return self._send(200, {"commands": CATALOG, "types": {str(k): v for k, v in DT_TITLES.items()}})
        if u.path == "/api/events":
            since = int(urllib.parse.parse_qs(u.query).get("since", ["0"])[0])
            BUS.last_poll = time.time()
            evs, last = BUS.events_since(since)
            return self._send(200, {"events": evs, "last": last, "device": BUS.dev.path, "error": BUS.error})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._guard() or not self._auth():
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(min(n, 65536)) or b"{}")
            self._send(*self.route(urllib.parse.urlparse(self.path).path, body))
        except (ValueError, KeyError, TypeError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def confirm_needed(self, level, message, frames, body):
        got = str(body.get("confirm", "")).strip().lower()
        ok = got == "tak" if level == "!" else got in ("ok", "tak")
        if ok:
            return None
        return 409, {"needs_confirm": True, "level": level, "message": message, "frames": [hexs([f["ad"], f["cm"]]) for f in frames]}

    def route(self, path, body):
        if path == "/api/back":
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
            import appwin
            return 200, {"ok": appwin.back_to_hub()}
        if path == "/api/save":
            import re as _re
            name = _re.sub(r"[^A-Za-z0-9._ -]", "_", os.path.basename(str(body.get("name", ""))))
            if os.path.splitext(name)[1].lower() not in (".txt", ".csv") or not name: return 400, {"error": "niedozwolona nazwa"}
            data = str(body.get("text", "")).encode("utf-8")
            if len(data) > 20 * 1024 * 1024: return 400, {"error": "plik za duzy"}
            folder = os.path.join(os.path.expanduser("~"), "Downloads"); os.makedirs(folder, exist_ok=True)
            base, ext = os.path.splitext(name); k, path_ = 1, os.path.join(folder, name)
            while os.path.exists(path_): k += 1; path_ = os.path.join(folder, f"{base}_{k}{ext}")
            with open(path_, "wb") as f: f.write(data)
            return 200, {"path": path_}
        if path == "/api/ui":
            try:
                import srvbase
                if body.get("lang") or body.get("theme") or body.get("accent"): srvbase.save_ui(body)
                return 200, srvbase.load_ui()
            except Exception: return 200, {"lang": "pl", "theme": "dark", "accent": "orange"}
        if path.startswith("/api/app/"):
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
            import appapi
            r = appapi.handle("POST", path, {}, body)
            if r: return r
        if path == "/api/update/check":
            return 200, (updater.api_check("dali") if updater else {"unsupported": True})
        if path == "/api/update/apply":
            if not updater: return 400, {"error": "niedostepne"}
            try: return 200, updater.api_apply("dali")
            except Exception as e: return 500, {"error": str(e)}
        if path == "/api/send":
            cmd = BY_ID[body["cmd"]]
            target = body.get("target") or {"type": "B", "n": 0}
            val = 0
            if cmd.get("param"):
                val = int(body["value"])
                if not cmd["param"]["min"] <= val <= cmd["param"]["max"]:
                    raise ValueError("wartosc poza zakresem")
            frames = frames_for(cmd, target, val)
            bad = T.frames_unsafe([(f["ad"], f["cm"]) for f in frames])
            if cmd["cat"] == "T" or bad:
                level = "T" if cmd["cat"] == "T" else "!"
                msg = cmd.get("warn") or "To jest komenda konfiguracyjna: zmieni zapisane ustawienia oprawy."
                if target.get("type") in ("B", "U"):
                    msg += " UWAGA: broadcast - dotyczy WSZYSTKICH opraw na magistrali."
                need = self.confirm_needed(level, msg, frames, body)
                if need:
                    return need
            res = {"ok": True, "results": BUS.run_sequence(frames)}
            if cmd["dt"] == 1 and cmd["cat"] == "T":
                shorts = [int(x) & 63 for x in (body.get("readback") or [])]
                if not shorts and target.get("type") == "S":
                    shorts = [int(target.get("n", 0)) & 63]
                if shorts:
                    res["readback"] = BUS.readback(shorts)
            return 200, res
        if path == "/api/raw":
            frames = parse_raw(str(body["raw"]))
            if T.frames_unsafe([(f["ad"], f["cm"]) for f in frames]):
                need = self.confirm_needed("!", "Surowa ramka moze zmieniac konfiguracje lub adresowanie.", frames, body)
                if need:
                    return need
            return 200, {"ok": True, "results": BUS.run_sequence(frames)}
        if path == "/api/scan":
            return 200, {"devices": BUS.scan()}
        if path == "/api/emergency":
            return 200, {"short": int(body["short"]), "result": BUS.emergency_status(int(body["short"]))}
        return 404, {"error": "not found"}


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    global BUS
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8791)
    ap.add_argument("--sim", action="store_true", help="symulator bez sprzetu")
    ap.add_argument("--idle-exit", type=int, default=0, help="zakoncz, gdy przez tyle sekund nikt nie odpytuje (okno zamkniete)")
    a = ap.parse_args()
    if a.sim: dev = SimDevice()
    else:
        try: dev = DaliUSB()
        except Exception as e: dev = NoDevice(str(e))
    BUS = Bus(dev)
    srv = Server(("127.0.0.1", a.port), Handler)
    print(f"DALI Tool: http://127.0.0.1:{a.port}/  urzadzenie: {dev.path}", flush=True)
    if a.idle_exit:
        def watchdog():
            while True:
                time.sleep(5)
                if time.time() - BUS.last_poll > a.idle_exit:
                    BUS.emit("info", time.time(), None, "Zamkniecie serwera (brak okna)")
                    os._exit(0)
        threading.Thread(target=watchdog, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
