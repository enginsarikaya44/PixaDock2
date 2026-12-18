"""Sistem göstergesi verisi (Qt'siz): işlemci, bellek ve ağ hızı.

Windows'ta doğrudan Win32 çağrılarıyla okunur (GetSystemTimes, GlobalMemoryStatusEx, GetIfTable); ek paket gerekmez.
Yüzde/hız hesapları saf fonksiyonlardır ve test edilebilir.
"""
import ctypes
import os
import time
from collections import deque

from .i18n import lang

HISTORY = 60                                   # grafiklerde tutulan örnek sayısı (saniyede bir)
_WRAP32 = 1 << 32


# ------------------------------------------------------------------ saf hesaplar
def cpu_percent(prev, cur):
    """İki (boşta, çekirdek, kullanıcı) ölçümü arasındaki işlemci kullanımı (%). Çekirdek süresi boşta süresini içerir."""
    if not prev or not cur: return None
    idle = cur[0] - prev[0]; total = (cur[1] - prev[1]) + (cur[2] - prev[2])
    if total <= 0: return None
    return max(0.0, min(100.0, 100.0 * (total - idle) / total))


def counter_delta(prev, cur, wrap=_WRAP32):
    """Sarmalayan (32 bit) sayaçlar için fark; sayaç sıfırlanmış gibi görünürse sarma kabul edilir."""
    if prev is None or cur is None: return 0
    d = cur - prev
    return d + wrap if d < 0 else d


def rate(prev, cur, seconds):
    """Bayt sayaçlarından saniyedeki bayt."""
    if seconds <= 0: return 0.0
    return counter_delta(prev, cur) / seconds


def fmt_rate(bps, language=None):
    """Ağ hızı yazımı: '0 KB/s', '820 KB/s', '1,4 MB/s' (Türkçede ondalık virgül)."""
    code = language or lang()
    if bps < 1024 * 1024:
        return f"{int(round(bps / 1024))} KB/s"
    text = f"{bps / (1024 * 1024):.1f}"
    if code != "en": text = text.replace(".", ",")
    return f"{text} MB/s"


def fmt_gb(n_bytes, language=None):
    code = language or lang()
    text = f"{n_bytes / (1024 ** 3):.1f}"
    return (text if code == "en" else text.replace(".", ",")) + " GB"


def level_color(p):
    """Doluluk rengi (çubuktaki renklerle aynı eşikler)."""
    return "#ff5d62" if p >= 80 else "#ffb02e" if p >= 50 else "#34d399"


# ------------------------------------------------------------------ Windows okumaları
class _FILETIME(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


class _MEMSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32), ("ullTotalPhys", ctypes.c_uint64),
                ("ullAvailPhys", ctypes.c_uint64), ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64), ("ullAvailExtendedVirtual", ctypes.c_uint64)]


class _MIB_IFROW(ctypes.Structure):
    _fields_ = [("wszName", ctypes.c_wchar * 256), ("dwIndex", ctypes.c_uint32), ("dwType", ctypes.c_uint32),
                ("dwMtu", ctypes.c_uint32), ("dwSpeed", ctypes.c_uint32), ("dwPhysAddrLen", ctypes.c_uint32),
                ("bPhysAddr", ctypes.c_ubyte * 8), ("dwAdminStatus", ctypes.c_uint32), ("dwOperStatus", ctypes.c_uint32),
                ("dwLastChange", ctypes.c_uint32), ("dwInOctets", ctypes.c_uint32), ("dwInUcastPkts", ctypes.c_uint32),
                ("dwInNUcastPkts", ctypes.c_uint32), ("dwInDiscards", ctypes.c_uint32), ("dwInErrors", ctypes.c_uint32),
                ("dwInUnknownProtos", ctypes.c_uint32), ("dwOutOctets", ctypes.c_uint32), ("dwOutUcastPkts", ctypes.c_uint32),
                ("dwOutNUcastPkts", ctypes.c_uint32), ("dwOutDiscards", ctypes.c_uint32), ("dwOutErrors", ctypes.c_uint32),
                ("dwOutQLen", ctypes.c_uint32), ("dwDescrLen", ctypes.c_uint32), ("bDescr", ctypes.c_ubyte * 256)]


_IF_TYPE_LOOPBACK = 24


def _ft(ft): return (ft.hi << 32) | ft.lo


def read_cpu_times():
    """(boşta, çekirdek, kullanıcı) — 100 ns birimleri. Windows dışında None."""
    if os.name != "nt": return None
    idle, kern, user = _FILETIME(), _FILETIME(), _FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)): return None
    return _ft(idle), _ft(kern), _ft(user)


def read_memory():
    """(yüzde, kullanılan bayt, toplam bayt) ya da None."""
    if os.name != "nt": return None
    m = _MEMSTATUSEX(); m.dwLength = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)): return None
    return int(m.dwMemoryLoad), int(m.ullTotalPhys - m.ullAvailPhys), int(m.ullTotalPhys)


def sum_octets(rows):
    """[(tür, gelen, giden)] satırlarından geri döngü (loopback) dışındakilerin toplamı."""
    inn = out = 0
    for typ, i, o in rows:
        if typ == _IF_TYPE_LOOPBACK: continue
        inn += i; out += o
    return inn % _WRAP32, out % _WRAP32


def read_net_octets():
    """(toplam gelen, toplam giden) bayt sayaçları (32 bit, sarar) ya da None."""
    if os.name != "nt": return None
    try:
        iph = ctypes.windll.iphlpapi
        size = ctypes.c_ulong(0)
        iph.GetIfTable(None, ctypes.byref(size), False)
        if not size.value: return None
        buf = ctypes.create_string_buffer(size.value)
        if iph.GetIfTable(buf, ctypes.byref(size), False) != 0: return None
        n = ctypes.c_uint32.from_buffer(buf).value
        off = ctypes.sizeof(ctypes.c_uint32)                    # dwNumEntries; satırların hizalaması 4 bayt
        n = min(n, (size.value - off) // ctypes.sizeof(_MIB_IFROW))
        rows = (_MIB_IFROW * n).from_buffer(buf, off)
        return sum_octets([(r.dwType, r.dwInOctets, r.dwOutOctets) for r in rows])
    except Exception:
        return None


# ------------------------------------------------------------------ örnekleyici
class SysSampler:
    """Her sample() çağrısında son değerleri hesaplar ve geçmişi (grafikler için) tutar.
    Okuyucular dışarıdan verilebilir (testler için)."""

    def __init__(self, cpu=read_cpu_times, mem=read_memory, net=read_net_octets, clock=time.monotonic):
        self._cpu, self._mem, self._net, self._clock = cpu, mem, net, clock
        self._prev_cpu = self._prev_net = None; self._prev_t = None
        self.cpu = self.mem = None; self.mem_used = self.mem_total = 0
        self.down = self.up = 0.0
        self.hist = {k: deque(maxlen=HISTORY) for k in ("cpu", "mem", "down", "up")}

    def sample(self):
        now = self._clock(); dt = (now - self._prev_t) if self._prev_t is not None else 0
        c = self._cpu()
        self.cpu = cpu_percent(self._prev_cpu, c) if c else None
        if c: self._prev_cpu = c
        m = self._mem()
        if m: self.mem, self.mem_used, self.mem_total = m
        n = self._net()
        if n and self._prev_net and dt > 0:
            self.down, self.up = rate(self._prev_net[0], n[0], dt), rate(self._prev_net[1], n[1], dt)
        if n: self._prev_net = n
        self._prev_t = now
        if self.cpu is not None: self.hist["cpu"].append(self.cpu)
        if self.mem is not None: self.hist["mem"].append(float(self.mem))
        self.hist["down"].append(self.down); self.hist["up"].append(self.up)
        return self.snapshot()

    def snapshot(self):
        return {"cpu": self.cpu, "mem": self.mem, "mem_used": self.mem_used, "mem_total": self.mem_total,
                "down": self.down, "up": self.up}

    def available(self):
        return self.cpu is not None or self.mem is not None
