"""Pil durumu ve gamepad (XInput) pil bilgisi."""
import ctypes
import os
import re
from .i18n import pct as pct_text, tr


# ----------------------------- PİL -----------------------------
class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)]

def battery_info():
    """(yüzde, şarjda_mı, kalan_saniye) döner; pil yoksa None."""
    if os.name != "nt": return None
    s = SYSTEM_POWER_STATUS()
    try:
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)): return None
    except Exception: return None
    if s.BatteryFlag == 128 or s.BatteryLifePercent == 255: return None
    return s.BatteryLifePercent, s.ACLineStatus == 1, s.BatteryLifeTime

# ----------------------------- GAMEPAD (XInput) -----------------------------
_xinput = None

if os.name == "nt":
    for _xlib in ("XInput1_4.dll", "XInput9_1_0.dll", "XInput1_3.dll"):
        try:
            _xinput = ctypes.WinDLL(_xlib); break
        except OSError:
            pass

class _XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [("wButtons", ctypes.c_ushort), ("bLeftTrigger", ctypes.c_ubyte),
                ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
                ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short)]

class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_ulong), ("Gamepad", _XINPUT_GAMEPAD)]

class _XINPUT_BATTERY(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]

_XI_BATT_DEVTYPE_GAMEPAD = 0x00

_XI_BATT_TYPE_WIRELESS   = 0x02

_XI_BATT_LEVEL_NAMES     = [tr("Boş"), tr("Az"), tr("Orta"), tr("Dolu")]

_XI_BATT_COLORS          = ["#ff5d62", "#ffb02e", "#ffc933", "#34d399"]

PAD_NAME_RE = re.compile(r"controller|gamepad|xbox|dualsense|dualshock|joy-?con|denetleyici|wireless pad", re.I)

def gamepad_poll():
    """XInput ile bağlı gamepad'ler: [(user_index, seviye_0_3_ya_da_None, durum)]
    durum: 'battery' (pilli: alkalin/NiMH) | 'wired' (XInput kablolu bildiriyor) | 'unknown'.
    NOT: XInput yalnızca 4 kaba seviye verir ve Bluetooth'ta çoğu denetleyiciyi 'kablolu' diye bildirir;
    gerçek yüzde BatteryPoller'dan (Windows pil raporu) gelir."""
    if not _xinput: return []
    result = []
    state = _XINPUT_STATE()
    for i in range(4):
        try:
            if _xinput.XInputGetState(i, ctypes.byref(state)) != 0: continue
            batt = _XINPUT_BATTERY()
            _xinput.XInputGetBatteryInformation(i, _XI_BATT_DEVTYPE_GAMEPAD, ctypes.byref(batt))
            if batt.BatteryType in (2, 3): level, st = min(int(batt.BatteryLevel), 3), "battery"   # alkalin / NiMH
            elif batt.BatteryType == 1: level, st = None, "wired"
            else: level, st = None, "unknown"
        except Exception:
            level, st = None, "unknown"
        result.append((i, level, st))
    return result


def merge_pads(xi, ext, bt):
    """XInput + Windows pil raporu (ext) + Bluetooth LE pil bilgisini (bt) tek listede birleştirir.
    Dönen: [(sıra, seviye_0_3 ya da None, yüzde ya da None, durum, ad, şarjda_mı)]
    durum: 'battery' | 'wired' | 'unknown'"""
    ext = [e for e in (ext or []) if isinstance(e, dict) and int(e.get("pct", -1)) >= 0]
    bt = [e for e in (bt or []) if isinstance(e, dict) and PAD_NAME_RE.search(str(e.get("name", "")))]
    pads = []
    for k in range(max(len(xi), len(ext)) or len(bt)):
        _i, lvl, st = xi[k] if k < len(xi) else (k, None, "unknown")
        e = ext[k] if k < len(ext) else None
        name = (e or {}).get("name") or ""
        pct = int(e["pct"]) if e else None
        charging = bool(e and e.get("status") == 3)
        if pct is None and k < len(bt):                    # Bluetooth LE pil bilgisi (ör. Xbox kolu)
            v = int(bt[k].get("pct", -1)); pct = v if v >= 0 else None
            name = name or str(bt[k].get("name", ""))
        if pct is not None:
            lvl = 0 if pct <= 10 else 1 if pct <= 35 else 2 if pct <= 70 else 3; st = "battery"
        pads.append((k, lvl, pct, st, name or tr("Denetleyici {0}").format(k + 1), charging))
    return pads


def pad_tooltip_lines(pads):
    """merge_pads sonucunu ipucu satırlarına çevirir."""
    lines = []
    for k, lvl, pct, st, name, charging in pads:
        if pct is not None: info = pct_text(pct) + (tr(" ⚡ şarj oluyor") if charging else "")
        elif st == "battery" and lvl is not None: info = _XI_BATT_LEVEL_NAMES[lvl]
        elif st == "wired": info = tr("Kablolu (veya pil bilgisi verilmiyor)")
        else: info = tr("pil bilgisi alınamadı")
        lines.append(tr("🎮 {0} — Pil: {1}").format(name, info))
    return lines
