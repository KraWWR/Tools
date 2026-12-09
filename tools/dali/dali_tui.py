#!/usr/bin/env python3
"""DALI Tool - terminalowy odpowiednik DALI Cockpit + DALI Monitor dla Lunatone DALI USB.

Podsluch magistrali + wysylanie komend z listy. Odpowiedzi w HEX i binarnie.
Uruchomienie: ./dali-tool.sh   (lub: python3 dali_tui.py [--sim])
"""
import curses
import datetime
import os
import queue
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dali_hid import DaliUSB, Event  # noqa: E402
from dali_tables import DEV_OPS, DT_NAMES  # noqa: E402

# ----------------------------------------------------------------------------
# Tabela komend IEC 62386-102 (16-bit forward frame)
# kind: cmd (bajt adresu z S=1), dapc (S=0, cm = poziom), special (ad staly, cm = dane)
# cat : C sterowanie, Q zapytanie, ! konfiguracja/adresowanie (wymaga potwierdzenia)
# param: (nazwa, min, max) - dodawane do kodu komendy (cmd) albo dane (special)
# ----------------------------------------------------------------------------
N16 = ("n", 0, 15)
CMDS = [
    ("DAPC - ustaw poziom (0-254)", "dapc", 0, "C", ("poziom", 0, 255)),
    ("OFF", "cmd", 0x00, "C", None),
    ("UP", "cmd", 0x01, "C", None),
    ("DOWN", "cmd", 0x02, "C", None),
    ("STEP UP", "cmd", 0x03, "C", None),
    ("STEP DOWN", "cmd", 0x04, "C", None),
    ("RECALL MAX LEVEL", "cmd", 0x05, "C", None),
    ("RECALL MIN LEVEL", "cmd", 0x06, "C", None),
    ("STEP DOWN AND OFF", "cmd", 0x07, "C", None),
    ("ON AND STEP UP", "cmd", 0x08, "C", None),
    ("ENABLE DAPC SEQUENCE", "cmd", 0x09, "C", None),
    ("GO TO SCENE n", "cmd", 0x10, "C", ("scena", 0, 15)),
    # zapytania
    ("QUERY STATUS", "cmd", 0x90, "Q", None),
    ("QUERY CONTROL GEAR PRESENT", "cmd", 0x91, "Q", None),
    ("QUERY LAMP FAILURE", "cmd", 0x92, "Q", None),
    ("QUERY LAMP POWER ON", "cmd", 0x93, "Q", None),
    ("QUERY LIMIT ERROR", "cmd", 0x94, "Q", None),
    ("QUERY RESET STATE", "cmd", 0x95, "Q", None),
    ("QUERY MISSING SHORT ADDRESS", "cmd", 0x96, "Q", None),
    ("QUERY VERSION NUMBER", "cmd", 0x97, "Q", None),
    ("QUERY CONTENT DTR0", "cmd", 0x98, "Q", None),
    ("QUERY DEVICE TYPE", "cmd", 0x99, "Q", None),
    ("QUERY PHYSICAL MINIMUM", "cmd", 0x9A, "Q", None),
    ("QUERY POWER FAILURE", "cmd", 0x9B, "Q", None),
    ("QUERY CONTENT DTR1", "cmd", 0x9C, "Q", None),
    ("QUERY CONTENT DTR2", "cmd", 0x9D, "Q", None),
    ("QUERY OPERATING MODE", "cmd", 0x9E, "Q", None),
    ("QUERY LIGHT SOURCE TYPE", "cmd", 0x9F, "Q", None),
    ("QUERY ACTUAL LEVEL", "cmd", 0xA0, "Q", None),
    ("QUERY MAX LEVEL", "cmd", 0xA1, "Q", None),
    ("QUERY MIN LEVEL", "cmd", 0xA2, "Q", None),
    ("QUERY POWER ON LEVEL", "cmd", 0xA3, "Q", None),
    ("QUERY SYSTEM FAILURE LEVEL", "cmd", 0xA4, "Q", None),
    ("QUERY FADE TIME / FADE RATE", "cmd", 0xA5, "Q", None),
    ("QUERY MANUFACTURER SPECIFIC MODE", "cmd", 0xA6, "Q", None),
    ("QUERY NEXT DEVICE TYPE", "cmd", 0xA7, "Q", None),
    ("QUERY EXTENDED FADE TIME", "cmd", 0xA8, "Q", None),
    ("QUERY CONTROL GEAR FAILURE", "cmd", 0xAA, "Q", None),
    ("QUERY SCENE LEVEL n", "cmd", 0xB0, "Q", ("scena", 0, 15)),
    ("QUERY GROUPS 0-7", "cmd", 0xC0, "Q", None),
    ("QUERY GROUPS 8-15", "cmd", 0xC1, "Q", None),
    ("QUERY RANDOM ADDRESS (H)", "cmd", 0xC2, "Q", None),
    ("QUERY RANDOM ADDRESS (M)", "cmd", 0xC3, "Q", None),
    ("QUERY RANDOM ADDRESS (L)", "cmd", 0xC4, "Q", None),
    ("READ MEMORY LOCATION", "cmd", 0xC5, "Q", None),
    # zapytania specyficzne dla typu (ENABLE DEVICE TYPE + zapytanie; Vertex pyta tak oprawe awaryjna DT1)
    ("DT1 QUERY EMERGENCY STATUS", "dtq", (1, 0xFD), "Q", None),
    ("DT1 QUERY EMERGENCY MODE", "dtq", (1, 0xFA), "Q", None),
    ("DT1 QUERY EMERGENCY FEATURES", "dtq", (1, 0xFB), "Q", None),
    ("DT1 QUERY EMERGENCY FAILURE STATUS", "dtq", (1, 0xFC), "Q", None),
    ("DT1 QUERY BATTERY CHARGE", "dtq", (1, 0xF1), "Q", None),
    ("DT1 QUERY EXTENDED VERSION NUMBER", "dtq", (1, 0xFF), "Q", None),
    ("DT8 QUERY GEAR FEATURES/STATUS", "dtq", (8, 0xF7), "Q", None),
    ("DT8 QUERY COLOUR STATUS", "dtq", (8, 0xF8), "Q", None),
    ("DT8 QUERY COLOUR TYPE FEATURES", "dtq", (8, 0xF9), "Q", None),
    ("DT8 QUERY EXTENDED VERSION NUMBER", "dtq", (8, 0xFF), "Q", None),
    # makro CCT DT8: DTR0/DTR1 = mirek, ENABLE DT8 + SET TEMPORARY Tc, ENABLE DT8 + ACTIVATE (wymaga potwierdzenia)
    ("DT8 USTAW CCT (Kelwiny)", "dt8cct", 0, "!", ("Kelwiny", 1000, 20000)),
    # konfiguracja (wysylane 2x, z potwierdzeniem)
    ("RESET", "cmd", 0x20, "!", None),
    ("STORE ACTUAL LEVEL IN DTR0", "cmd", 0x21, "!", None),
    ("STORE DTR0 AS MAX LEVEL", "cmd", 0x2A, "!", None),
    ("STORE DTR0 AS MIN LEVEL", "cmd", 0x2B, "!", None),
    ("STORE DTR0 AS SYSTEM FAILURE LEVEL", "cmd", 0x2C, "!", None),
    ("STORE DTR0 AS POWER ON LEVEL", "cmd", 0x2D, "!", None),
    ("STORE DTR0 AS FADE TIME", "cmd", 0x2E, "!", None),
    ("STORE DTR0 AS FADE RATE", "cmd", 0x2F, "!", None),
    ("STORE DTR0 AS SCENE n", "cmd", 0x40, "!", ("scena", 0, 15)),
    ("REMOVE FROM SCENE n", "cmd", 0x50, "!", ("scena", 0, 15)),
    ("ADD TO GROUP n", "cmd", 0x60, "!", ("grupa", 0, 15)),
    ("REMOVE FROM GROUP n", "cmd", 0x70, "!", ("grupa", 0, 15)),
    ("STORE DTR0 AS SHORT ADDRESS", "cmd", 0x80, "!", None),
    ("ENABLE WRITE MEMORY", "cmd", 0x81, "!", None),
    # komendy specjalne (adres staly, wpisujesz bajt danych)
    ("DTR0 = dane", "special", 0xA3, "!", ("dane", 0, 255)),
    ("DTR1 = dane", "special", 0xC3, "!", ("dane", 0, 255)),
    ("DTR2 = dane", "special", 0xC5, "!", ("dane", 0, 255)),
    ("ENABLE DEVICE TYPE x", "special", 0xC1, "C", ("typ", 0, 255)),
    ("TERMINATE", "special", 0xA1, "!", None),
    ("INITIALISE", "special", 0xA5, "!", ("dane", 0, 255)),
    ("RANDOMISE", "special", 0xA7, "!", None),
    ("COMPARE", "special", 0xA9, "!", None),
    ("WITHDRAW", "special", 0xAB, "!", None),
    ("SEARCHADDR H", "special", 0xB1, "!", ("dane", 0, 255)),
    ("SEARCHADDR M", "special", 0xB3, "!", ("dane", 0, 255)),
    ("SEARCHADDR L", "special", 0xB5, "!", ("dane", 0, 255)),
    ("PROGRAM SHORT ADDRESS", "special", 0xB7, "!", ("dane", 0, 255)),
    ("VERIFY SHORT ADDRESS", "special", 0xB9, "!", ("dane", 0, 255)),
    ("QUERY SHORT ADDRESS", "special", 0xBB, "!", None),
    ("WRITE MEMORY LOCATION", "special", 0xC7, "!", ("dane", 0, 255)),
]

SPECIAL = {
    0xA1: "TERMINATE", 0xA3: "DTR0", 0xA5: "INITIALISE", 0xA7: "RANDOMISE",
    0xA9: "COMPARE", 0xAB: "WITHDRAW", 0xB1: "SEARCHADDRH", 0xB3: "SEARCHADDRM",
    0xB5: "SEARCHADDRL", 0xB7: "PROGRAM SHORT ADDRESS", 0xB9: "VERIFY SHORT ADDRESS",
    0xBB: "QUERY SHORT ADDRESS", 0xBD: "PHYSICAL SELECTION", 0xC1: "ENABLE DEVICE TYPE",
    0xC3: "DTR1", 0xC5: "DTR2", 0xC7: "WRITE MEMORY LOCATION", 0xC9: "WRITE MEMORY LOCATION NO REPLY",
}
CMD_NAMES = {c[2]: c[0] for c in CMDS if c[1] == "cmd" and not c[4]}
RANGES = [  # (od, do, nazwa bazowa)
    (0x10, 0x1F, "GO TO SCENE"), (0x40, 0x4F, "STORE DTR0 AS SCENE"), (0x50, 0x5F, "REMOVE FROM SCENE"),
    (0x60, 0x6F, "ADD TO GROUP"), (0x70, 0x7F, "REMOVE FROM GROUP"), (0xB0, 0xBF, "QUERY SCENE LEVEL"),
]
CMD_NAMES.update({0x22: "?", 0x30: "SET EXTENDED FADE TIME"})
STATUS_BITS = ["gear failure", "lamp failure", "lamp on", "limit error",
               "fade running", "reset state", "missing short addr", "power failure"]
LEVEL_QUERIES = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0x9A} | set(range(0xB0, 0xC0))
YESNO_QUERIES = {0x91, 0x92, 0x93, 0x94, 0x95, 0x96, 0x9B, 0xAA}


def addr_text(ad):
    if ad >= 0xFC:
        return "Broadcast" if ad >= 0xFE else "Broadcast unaddr."
    if ad < 0x80:
        return f"Short {ad >> 1}"
    if ad < 0xA0:
        return f"Group {(ad >> 1) & 0x0F}"
    return "special"


DEV_SPECIAL = {  # ramki 24 bit: C1, opcode, parametr (IEC 62386-103)
    0x00: "TERMINATE", 0x01: "INITIALISE", 0x02: "RANDOMISE", 0x03: "COMPARE", 0x04: "WITHDRAW",
    0x05: "SEARCHADDRH", 0x06: "SEARCHADDRM", 0x07: "SEARCHADDRL", 0x08: "PROGRAM SHORT ADDRESS",
    0x09: "VERIFY SHORT ADDRESS", 0x0A: "QUERY SHORT ADDRESS", 0x20: "WRITE MEMORY LOCATION",
    0x21: "WRITE MEMORY LOCATION NO REPLY", 0x30: "DTR0", 0x31: "DTR1", 0x32: "DTR2", 0x33: "SEND TESTFRAME",
}


def decode24(b0, b1, b2):
    """Opis ramki 24 bit DALI-2 (urzadzenia sterujace): adres, instancja, opcode."""
    if b0 == 0xC1:
        return f"[dev special] {DEV_SPECIAL.get(b1, f'0x{b1:02X}')} {b2} (0x{b2:02X})"
    if 0xC1 < b0 <= 0xFB and b0 & 1:
        return f"special 0x{b0:02X} 0x{b1:02X} 0x{b2:02X}"
    who = {0xFF: "Broadcast", 0xFD: "Broadcast unaddr."}.get(b0)
    if who is None:
        who = f"Short {b0 >> 1}" if b0 < 0x80 else f"DevGroup {(b0 >> 1) & 0x1F}"
    inst = {0xFE: "device", 0xFF: "all inst."}.get(b1, f"inst {b1}" if b1 < 0x20 else f"inst 0x{b1:02X}")
    return f"{who} [{inst}] {DEV_OPS.get(b2, f'opcode 0x{b2:02X}')}"


def decode(ad, cm, dt=None):
    """Opis ramki forward 16 bit. dt = typ urzadzenia z poprzedniego ENABLE DEVICE TYPE."""
    if 0xA0 <= ad < 0xFC:
        name = SPECIAL.get(ad, "special 0x%02X" % ad)
        return f"{name} {cm} (0x{cm:02X})"
    who = addr_text(ad)
    if not ad & 1:
        return f"{who} DAPC {cm}" + ("  (STOP FADE)" if cm == 255 else f"  ({level_pct(cm)})")
    if dt is not None and cm >= 0xE0:
        return f"{who} [DT{dt}] " + DT_NAMES.get(dt, {}).get(cm, f"cmd 0x{cm:02X}")
    name = CMD_NAMES.get(cm)
    if name is None:
        for lo, hi, base in RANGES:
            if lo <= cm <= hi:
                name = f"{base} {cm - lo}"
                break
    if name is None:
        name = f"cmd 0x{cm:02X}" + ("  (DT-specific?)" if cm >= 0xE0 else "")
    return f"{who} {name}"


def level_pct(v):
    if v == 0:
        return "0%"
    if v == 255:
        return "MASK"
    pct = 10 ** ((v - 1) / (253 / 3) - 1)
    return ("%.0f%%" if pct >= 10 else "%.1f%%") % pct


def interpret(cm, v):
    if cm == 0x90:
        on = [n for i, n in enumerate(STATUS_BITS) if v >> i & 1]
        return "status: " + (", ".join(on) if on else "-")
    if cm in LEVEL_QUERIES:
        return f"poziom {v} ({level_pct(v)})"
    if cm in YESNO_QUERIES:
        return "= TAK (YES)" if v == 0xFF else ""
    return ""


def frames_unsafe(frames, dt=None):
    """Zwraca ramki wymagajace potwierdzenia. Kontekst ENABLE DEVICE TYPE: zapytania DT-specyficzne sa bezpieczne."""
    bad = []
    for ad, cm in frames:
        if ad == 0xC1:
            dt = cm
            continue
        addressed = ad < 0xA0 or ad >= 0xFC
        if dt is not None and addressed and ad & 1 and cm >= 0xE0:
            ok = DT_NAMES.get(dt, {}).get(cm, "").startswith("QUERY")
        else:
            ok = is_safe(ad, cm)
        if not ok:
            bad.append((ad, cm))
        if addressed:
            dt = None
    return bad


def is_safe(ad, cm):
    """Bezpieczne = sterowanie/zapytania. Reszta (konfiguracja, adresowanie, DTR) wymaga potwierdzenia."""
    if ad == 0xC1:  # sam ENABLE DEVICE TYPE to tylko prefiks
        return True
    if 0xA0 <= ad < 0xFC:
        return False
    if not ad & 1:
        return True
    return cm < 0x20 or 0x90 <= cm <= 0xDF


def needs_twice(ad, cm):
    if ad in (0xA5, 0xA7):
        return True
    addressed = ad < 0xA0 or ad >= 0xFC
    return addressed and bool(ad & 1) and 0x20 <= cm <= 0x81


def parse_num(s):
    s = s.strip().lower().replace(" ", "")
    if not s:
        raise ValueError
    if s.startswith("0x"):
        return int(s, 16)
    if s.isdigit():
        return int(s)
    return int(s, 16)


# ----------------------------------------------------------------------------
class Sim:
    """Symulator (--sim) do testow bez sprzetu."""
    path = "SIMULATOR"

    def __init__(self):
        self.q = queue.Queue()
        self._sn = 0
        threading.Thread(target=self._noise, daemon=True).start()

    def _noise(self):
        i = 0
        while True:
            time.sleep(3)
            i += 1
            self.q.put(Event("fwd", time.time(), bytes(64), 0xFE, (i * 37) % 255, 0))
            self.q.put(Event("fwd24", time.time(), bytes([0x11, 0x76, 0, (i * 2 + 1) & 0x7F, 0xFE, 0x30]) + bytes(58), 0x03, 0xFE, 0))

    def read_event(self, timeout=0.5):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def send16(self, ad, cm):
        self._sn = self._sn % 255 + 1
        now = time.time()
        self.q.put(Event("fwd", now, bytes(64), ad, cm, self._sn))
        if ad & 1 and ad < 0xA0 and cm >= 0x90:
            time.sleep(0.02)
            self.q.put(Event("bwd", time.time(), bytes([0x12, 0x72]) + bytes(62), None, 0x0D if cm == 0x90 else 0xFE, self._sn))
        else:
            self.q.put(Event("tx_noresp", time.time(), bytes(64), ad, cm, self._sn))
        return self._sn

    def close(self):
        pass


class App:
    LW = 40  # szerokosc panelu komend

    def __init__(self, scr, dev):
        self.scr, self.dev = scr, dev
        self.q = queue.Queue()
        self.lines = []          # (tekst, kolor)
        self.scroll = 0          # 0 = ogon logu
        self.addr = ("B", 0)     # B broadcast, U unaddressed, S short n, G group n
        self.sel = 0
        self.top = 0
        self.filter = ""
        self.show_raw = False
        self.msg = ""
        self.sent = {}           # numer sekwencyjny ramki -> czy oczekujemy odpowiedzi
        self.dt = None           # typ urzadzenia z ostatniego ENABLE DEVICE TYPE (kontekst dekodowania)
        self.last_cmd = None     # (cm, ts, dt) ostatnia ramka z komenda - do interpretacji odpowiedzi
        self.hide_bus = False    # ukryj ruch innych masterow
        self.hide24 = False      # ukryj ramki 24 bit
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
        self.logpath = os.path.join(HERE, "logs", datetime.datetime.now().strftime("dali-%Y%m%d-%H%M%S.log"))
        self.logf = open(self.logpath, "a", buffering=1)
        self.running = True
        threading.Thread(target=self._reader, daemon=True).start()
        curses.start_color()
        curses.use_default_colors()
        for i, c in enumerate([curses.COLOR_GREEN, curses.COLOR_CYAN, curses.COLOR_YELLOW,
                               curses.COLOR_RED, curses.COLOR_MAGENTA, curses.COLOR_WHITE], 1):
            curses.init_pair(i, c, -1)
        curses.curs_set(0)
        scr.keypad(True)
        scr.timeout(50)
        self.add("--", f"Urzadzenie: {dev.path}   log: {self.logpath}", 6)
        self.add("--", "Podsluch aktywny. Strzalki: wybor komendy, Enter: wyslij, ?: pomoc", 6)

    # --- watek odczytu
    def _reader(self):
        while self.running:
            try:
                ev = self.dev.read_event(0.2)
            except Exception as e:  # urzadzenie odpiete itp.
                self.q.put(("error", e))
                return
            if ev:
                self.q.put(ev)

    # --- log
    def add(self, tag, text, color=6, ts=None):
        t = datetime.datetime.fromtimestamp(ts or time.time()).strftime("%H:%M:%S.%f")[:-3]
        line = f"{t} {tag:<4} {text}"
        self.lines.append((line, color))
        self.logf.write(line + "\n")
        if self.scroll:
            self.scroll += 1

    def frame_text(self, ad, cm):
        return f"{ad:02X} {cm:02X}  {ad:08b} {cm:08b}  "

    def drain(self):
        while True:
            try:
                ev = self.q.get_nowait()
            except queue.Empty:
                return
            if isinstance(ev, tuple):
                self.add("ERR", f"Blad urzadzenia: {ev[1]}", 4)
                continue
            if self.show_raw:
                self.add("RAW", f"{ev.kind:9s} {ev.raw[:12].hex(' ')}", 5, ev.ts)
            if ev.kind == "fwd":
                txt = self.describe(ev.ad, ev.cm)
                if not self.hide_bus:
                    self.add("BUS", self.frame_text(ev.ad, ev.cm) + txt, 3, ev.ts)
            elif ev.kind == "fwd24":
                b0, b1, b2 = ev.raw[3], ev.raw[4], ev.raw[5]
                if not (self.hide_bus or self.hide24):
                    self.add("B24", f"{b0:02X} {b1:02X} {b2:02X}  {b0:08b} {b1:08b} {b2:08b}  " + decode24(b0, b1, b2), 3, ev.ts)
            elif ev.kind == "bwd":
                v = ev.cm
                note = ""
                if self.last_cmd and self.last_cmd[2] is None and ev.ts - self.last_cmd[1] < 1.0:
                    note = interpret(self.last_cmd[0], v)
                ours = ev.raw[0] == 0x12  # odpowiedz na nasza ramke; 0x11 = odpowiedz na zapytanie innego mastera
                if ours or not self.hide_bus:
                    self.add("RX" if ours else "BUS<", f"{v:02X}        {v:08b}           odpowiedz = {v}  {note}",
                             1 if ours else 3, ev.ts)
            elif ev.kind == "tx_noresp":
                if self.sent.pop(ev.sn, False):
                    self.add("RX", "brak odpowiedzi (NO)", 5, ev.ts)

    # --- komendy
    def visible(self):
        f = self.filter.lower()
        return [c for c in CMDS if f in c[0].lower()]

    def addr_label(self):
        k, n = self.addr
        return {"B": "Broadcast", "U": "Broadcast unaddressed", "S": f"Short {n}", "G": f"Group {n}"}[k]

    def addr_byte(self, s_bit):
        k, n = self.addr
        base = {"B": 0xFE, "U": 0xFC, "S": n << 1, "G": 0x80 | (n << 1)}[k]
        return base | s_bit

    def prompt(self, label):
        H, W = self.scr.getmaxyx()
        buf = ""
        self.scr.timeout(-1)
        curses.curs_set(1)
        try:
            while True:
                self.scr.move(H - 2, 0)
                self.scr.clrtoeol()
                self.scr.addnstr(H - 2, 0, label + buf, W - 1, curses.A_BOLD)
                self.scr.move(H - 2, min(len(label + buf), W - 2))
                self.scr.refresh()
                k = self.scr.getch()
                if k in (10, 13, curses.KEY_ENTER):
                    return buf
                if k == 27:
                    return None
                if k in (127, 8, curses.KEY_BACKSPACE):
                    buf = buf[:-1]
                elif 32 <= k < 127:
                    buf += chr(k)
        finally:
            curses.curs_set(0)
            self.scr.timeout(50)

    def describe(self, ad, cm):
        """Opis ramki 16 bit z kontekstem ENABLE DEVICE TYPE; aktualizuje stan kontekstu."""
        txt = decode(ad, cm, self.dt)
        addressed = ad < 0xA0 or ad >= 0xFC
        if addressed and ad & 1:
            self.last_cmd = (cm, time.time(), self.dt)
        if ad == 0xC1:
            self.dt = cm
        elif addressed:
            self.dt = None
        return txt

    def transmit(self, ad, cm, twice=False):
        addressed = ad < 0xA0 or ad >= 0xFC
        if self.dt is not None and addressed and ad & 1 and cm >= 0xE0:
            is_query = DT_NAMES.get(self.dt, {}).get(cm, "").startswith("QUERY")
        else:
            is_query = addressed and bool(ad & 1) and cm >= 0x90
        expects = is_query or ad in (0xA9, 0xB9, 0xBB, 0xC7)
        txt = self.describe(ad, cm)
        for i in range(2 if twice else 1):
            sn = self.dev.send16(ad, cm)
            self.sent[sn] = expects
            if len(self.sent) > 64:
                self.sent.pop(next(iter(self.sent)))
            self.add("TX", self.frame_text(ad, cm) + txt + (" (2x)" if twice and i == 0 else ""), 2)
            if twice and i == 0:
                time.sleep(0.03)

    def send_frames(self, frames, label, twice=None):
        """frames: lista (adres, komenda). Wymaga TAK gdy cos jest konfiguracja/adresowaniem/DTR."""
        bad = frames_unsafe(frames, self.dt if len(frames) == 1 else None)
        if bad:
            what = decode(*bad[0]) if len(frames) == 1 else f"{label} ({len(frames)} ramek, w tym konfiguracja/DTR)"
            s = self.prompt(f"UWAGA konfiguracja/adresowanie: {what} -> wpisz TAK aby wyslac: ")
            if (s or "").strip().lower() not in ("tak", "yes"):
                self.msg = "Anulowano"
                return
        for i, (ad, cm) in enumerate(frames):
            self.transmit(ad, cm, needs_twice(ad, cm) if twice is None else twice)
            if i < len(frames) - 1:
                time.sleep(0.03)

    def send_selected(self):
        items = self.visible()
        if not items:
            return
        label, kind, code, cat, param = items[self.sel]
        val = 0
        if param:
            s = self.prompt(f"{label}: {param[0]} [{param[1]}-{param[2]}, dziesietnie lub 0xHEX]: ")
            if s is None:
                return
            try:
                val = parse_num(s)
                assert param[1] <= val <= param[2]
            except Exception:
                self.msg = "Zla wartosc"
                return
        if kind == "dapc":
            frames = [(self.addr_byte(0), val)]
        elif kind == "special":
            frames = [(code, val)]
        elif kind == "dtq":
            frames = [(0xC1, code[0]), (self.addr_byte(1), code[1])]
        elif kind == "dt8cct":
            mirek = round(1_000_000 / val)
            frames = [(0xA3, mirek & 0xFF), (0xC3, mirek >> 8),
                      (0xC1, 8), (self.addr_byte(1), 0xE7), (0xC1, 8), (self.addr_byte(1), 0xE2)]
            self.msg = f"{val} K = {mirek} mirek"
        else:
            frames = [(self.addr_byte(1), code + (val if param else 0))]
        self.send_frames(frames, label)

    def confirm_and_send(self, ad, cm, twice=None):
        self.send_frames([(ad, cm)], decode(ad, cm), twice)

    def raw_send(self):
        s = self.prompt("RAW hex [adres komenda, np. FF 90, opcjonalnie x2]: ")
        if not s:
            return
        try:
            parts = s.lower().split()
            twice = False
            if parts and parts[-1] == "x2":
                twice, parts = True, parts[:-1]
            if len(parts) == 1 and len(parts[0]) == 4:
                parts = [parts[0][:2], parts[0][2:]]
            ad, cm = int(parts[0], 16), int(parts[1], 16)
            assert 0 <= ad <= 255 and 0 <= cm <= 255 and len(parts) == 2
        except Exception:
            self.msg = "Zly format (dwa bajty hex)"
            return
        self.confirm_and_send(ad, cm, twice or needs_twice(ad, cm))

    def set_address(self):
        s = self.prompt("Adres: b=broadcast, u=unaddressed, 0-63=short, g0-g15=grupa: ")
        if not s:
            return
        s = s.strip().lower()
        try:
            if s == "b":
                self.addr = ("B", 0)
            elif s == "u":
                self.addr = ("U", 0)
            elif s.startswith("g"):
                n = int(s[1:])
                assert 0 <= n <= 15
                self.addr = ("G", n)
            else:
                n = int(s)
                assert 0 <= n <= 63
                self.addr = ("S", n)
        except Exception:
            self.msg = "Zly adres"

    def help(self):
        for t in ["Klawisze: Up/Down wybor | Enter wyslij | a adres | x RAW hex | / filtr | PgUp/PgDn log",
                  "          End do konca logu | c wyczysc | b ukryj/pokaz BUS | d ukryj/pokaz ramki 24-bit | r surowe raporty HID | q wyjscie",
                  "Kolory:   zolty BUS/B24/BUS< = ruch innych masterow (Vertex) | TX = wyslane | zielony RX = odpowiedz na Twoja ramke",
                  "Komendy [!] (konfiguracja/adresowanie) wymagaja wpisania TAK; konfiguracja idzie 2x (wymog DALI)."]:
            self.add("--", t, 6)

    # --- rysowanie
    def draw(self):
        scr = self.scr
        H, W = scr.getmaxyx()
        scr.erase()
        if H < 10 or W < 60:
            scr.addstr(0, 0, "Powieksz okno terminala")
            scr.refresh()
            return
        flags = ("  [BUS ukryty]" if self.hide_bus else "") + ("  [24-bit ukryte]" if self.hide24 else "")
        head = f" DALI Tool | {self.dev.path} | adres: {self.addr_label()}  [a] zmien{flags} "
        scr.addnstr(0, 0, head.ljust(W), W - 1, curses.A_REVERSE)
        LW = self.LW
        items = self.visible()
        self.sel = max(0, min(self.sel, len(items) - 1))
        rows = H - 4
        if self.sel < self.top:
            self.top = self.sel
        if self.sel >= self.top + rows:
            self.top = self.sel - rows + 1
        colors = {"C": curses.color_pair(1), "Q": curses.color_pair(2), "!": curses.color_pair(4)}
        for i in range(rows):
            idx = self.top + i
            if idx >= len(items):
                break
            lab, kind, code, cat, param = items[idx]
            attr = colors[cat] | (curses.A_REVERSE if idx == self.sel else 0)
            scr.addnstr(1 + i, 0, f" {cat} {lab}".ljust(LW - 1), LW - 1, attr)
        for y in range(1, H - 2):
            scr.addch(y, LW - 1, curses.ACS_VLINE)
        # log
        lw = W - LW - 1
        n = H - 3
        total = len(self.lines)
        self.scroll = max(0, min(self.scroll, max(0, total - n)))
        end = total - self.scroll
        for i, (txt, col) in enumerate(self.lines[max(0, end - n):end]):
            scr.addnstr(1 + i, LW, txt, lw, curses.color_pair(col))
        if self.scroll:
            scr.addnstr(0, W - 14, f" [PgDn/End] +{self.scroll} ", 14, curses.A_REVERSE | curses.A_BOLD)
        status = self.msg or (f"filtr: {self.filter}" if self.filter else "")
        scr.addnstr(H - 2, 0, status, W - 1, curses.A_BOLD | curses.color_pair(3))
        scr.addnstr(H - 1, 0, " Enter wyslij | a adres | x RAW | / filtr | PgUp/PgDn log | b BUS | d 24-bit | r raw | c clear | ? pomoc | q wyjscie".ljust(W),
                    W - 1, curses.A_REVERSE)
        scr.refresh()

    def key(self, k):
        self.msg = ""
        n = len(self.visible())
        H = self.scr.getmaxyx()[0]
        if k in (ord("q"), ord("Q")):
            self.running = False
        elif k == curses.KEY_UP:
            self.sel = max(0, self.sel - 1)
        elif k == curses.KEY_DOWN:
            self.sel = min(n - 1, self.sel + 1)
        elif k == curses.KEY_HOME:
            self.sel = 0
        elif k in (10, 13, curses.KEY_ENTER):
            self.send_selected()
        elif k == ord("a"):
            self.set_address()
        elif k == ord("x"):
            self.raw_send()
        elif k == ord("/"):
            s = self.prompt("Filtr komend (pusty = wszystkie): ")
            if s is not None:
                self.filter, self.sel, self.top = s.strip(), 0, 0
        elif k == curses.KEY_PPAGE:
            self.scroll += H - 5
        elif k == curses.KEY_NPAGE:
            self.scroll = max(0, self.scroll - (H - 5))
        elif k == curses.KEY_END:
            self.scroll = 0
        elif k == ord("c"):
            self.lines.clear()
            self.scroll = 0
        elif k == ord("b"):
            self.hide_bus = not self.hide_bus
            self.msg = "ruch innych masterow: " + ("UKRYTY" if self.hide_bus else "widoczny")
        elif k == ord("d"):
            self.hide24 = not self.hide24
            self.msg = "ramki 24-bit: " + ("UKRYTE" if self.hide24 else "widoczne")
        elif k == ord("r"):
            self.show_raw = not self.show_raw
            self.msg = "surowe raporty HID: " + ("wlaczone" if self.show_raw else "wylaczone")
        elif k in (ord("?"), ord("h")):
            self.help()

    def run(self):
        while self.running:
            self.drain()
            self.draw()
            k = self.scr.getch()
            if k != -1:
                self.key(k)
        self.logf.close()


def main(scr, dev):
    App(scr, dev).run()


if __name__ == "__main__":
    dev = Sim() if "--sim" in sys.argv else DaliUSB()
    try:
        curses.wrapper(main, dev)
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()
