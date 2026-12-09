"""Minimalny sterownik Lunatone/Tridonic DALI USB (17b5:0020) przez /dev/hidraw.

Format ramek wg python-dali (dali/driver/tridonic.py), raporty po 64 bajty:
  do urzadzenia: 12 sn 00 ty 00 ec ad cm ...      (ty 03 = ramka 16 bit)
  z urzadzenia : dr ty 00 ec ad cm st st sn ...
     dr 0x11 = strona DALI (ruch na magistrali), 0x12 = odpowiedz na nasza ramke USB
     ty 0x71 brak odpowiedzi, 0x72 odpowiedz (cm = bajt odpowiedzi), 0x73 zakonczono, 0x74 broadcast
"""
import glob
import os
import select
import struct
import threading
import time

VID, PID = 0x17B5, 0x0020


def find_hidraw():
    for uevent in glob.glob("/sys/class/hidraw/hidraw*/device/uevent"):
        try:
            txt = open(uevent).read()
        except OSError:
            continue
        if f"HID_ID=0003:{VID:08X}:{PID:08X}" in txt:
            return "/dev/" + uevent.split("/")[4]
    return None


class Event:
    """Zdarzenie z magistrali: kind = 'fwd' | 'bwd' | 'tx_done' | 'tx_noresp' | 'unk'."""

    def __init__(self, kind, ts, raw, ad=None, cm=None, sn=None):
        self.kind, self.ts, self.raw, self.ad, self.cm, self.sn = kind, ts, raw, ad, cm, sn

    def __repr__(self):
        return f"Event({self.kind} ad={self.ad} cm={self.cm} sn={self.sn})"


def parse(data: bytes) -> Event:
    ts = time.time()
    dr, ty = data[0], data[1]
    ad, cm, sn = data[4], data[5], data[8]
    if dr == 0x11:
        if ty in (0x73, 0x74):
            return Event("fwd", ts, data, ad, cm, sn)
        if ty == 0x76:  # ramka 24 bit (DALI-2 urzadzenia sterujace): bajty 3,4,5 = adres, instancja, opcode
            return Event("fwd24", ts, data, data[3], data[4], sn)
        if ty == 0x72:
            return Event("bwd", ts, data, None, cm, sn)
    elif dr == 0x12:
        if ty == 0x72:
            return Event("bwd", ts, data, None, cm, sn)
        if ty == 0x71:
            return Event("tx_noresp", ts, data, ad, cm, sn)
        if ty == 0x73:
            return Event("tx_done", ts, data, ad, cm, sn)
    return Event("unk", ts, data, ad, cm, sn)


class DaliUSB:
    def __init__(self, path=None):
        self.path = path or find_hidraw()
        if not self.path:
            raise RuntimeError("Nie znaleziono Lunatone DALI USB (17b5:0020)")
        self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        self._sn = 0
        self._lock = threading.Lock()

    def close(self):
        os.close(self.fd)

    def read_event(self, timeout=0.5):
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return None
        data = os.read(self.fd, 64)
        return parse(data) if data else None

    def send16(self, ad: int, cm: int) -> int:
        """Wysyla ramke forward 16 bit. Zwraca numer sekwencyjny."""
        with self._lock:
            self._sn = self._sn % 255 + 1
            sn = self._sn
            os.write(self.fd, struct.pack("BBBBBBBB", 0x12, sn, 0, 0x03, 0, 0, ad, cm) + b"\x00" * 56)
            return sn
