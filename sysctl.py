"""Sistem denetimi: ses (Core Audio/COM), Wi-Fi (WLAN), Rahatsız Etmeyin, parlaklık, radyolar (PowerShell)."""
import base64
import ctypes
import json
import os
import subprocess
import sys
import uuid


# ----------------------------- SİSTEM DENETİMİ (ses, Wi-Fi, parlaklık, rahatsız etmeyin) -----------------------------
class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]
    def __init__(self, s=None):
        super().__init__()
        if s: ctypes.memmove(ctypes.byref(self), uuid.UUID(s).bytes_le, 16)

class _PROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", ctypes.c_uint32)]

CLSID_MMDeviceEnumerator = GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")

IID_IMMDeviceEnumerator = GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")

IID_IAudioEndpointVolume = GUID("5CDF2C82-841E-4546-9722-0CF74078229A")

CLSID_PolicyConfigClient = GUID("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9")

IID_IPolicyConfig = GUID("F8679F50-850A-41CF-9C72-430F290290C8")

PKEY_FRIENDLY_NAME = ("A45C254E-DF1C-4EFD-8020-67D146A850E0", 14)

if os.name == "nt":
    try:
        ctypes.windll.ole32.CoCreateInstance.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        ctypes.windll.ole32.CoCreateInstance.restype = ctypes.c_long
        ctypes.windll.ole32.PropVariantClear.argtypes = [ctypes.c_void_p]
    except Exception:
        pass

def _vcall(this, idx, argtypes, *args):
    """COM nesnesinin sanal tablosundaki idx. metodunu çağırır (HRESULT döner)."""
    vtbl = ctypes.cast(this, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(vtbl[idx])
    return fn(this, *args)

def _release(obj):
    if obj: _vcall(obj, 2, ())

def _co_create(clsid, iid):
    p = ctypes.c_void_p()
    hr = ctypes.windll.ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid), ctypes.byref(p))   # CLSCTX_ALL
    return p.value if hr == 0 and p.value else None

class AudioCtl:
    """Varsayılan ses çıkışı: seviye, sessiz, aygıt listesi, varsayılan aygıtı değiştirme (Core Audio / COM).
    Yalnızca ana (arayüz) iş parçacığından çağrılmalı."""
    def _with_volume(self, func):
        if os.name != "nt": return None
        en = _co_create(CLSID_MMDeviceEnumerator, IID_IMMDeviceEnumerator)
        if not en: return None
        dev = ctypes.c_void_p(); ep = ctypes.c_void_p()
        try:
            # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender=0, eMultimedia=1)
            if _vcall(en, 4, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)), 0, 1, ctypes.byref(dev)) != 0 or not dev.value:
                return None
            # IMMDevice::Activate(IAudioEndpointVolume)
            if _vcall(dev.value, 3, (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
                      ctypes.byref(IID_IAudioEndpointVolume), 23, None, ctypes.byref(ep)) != 0 or not ep.value:
                return None
            return func(ep.value)
        except Exception:
            return None
        finally:
            _release(ep.value); _release(dev.value); _release(en)

    def get_volume(self):
        """(0.0-1.0, sessiz_mi) ya da None"""
        def f(ep):
            v = ctypes.c_float(); m = ctypes.c_int()
            if _vcall(ep, 9, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(v)) != 0: return None   # GetMasterVolumeLevelScalar
            _vcall(ep, 15, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(m))                          # GetMute
            return float(v.value), bool(m.value)
        return self._with_volume(f)

    def set_volume(self, x):
        x = max(0.0, min(1.0, float(x)))
        return self._with_volume(lambda ep: _vcall(ep, 7, (ctypes.c_float, ctypes.c_void_p), x, None) == 0)   # SetMasterVolumeLevelScalar

    def set_mute(self, on):
        return self._with_volume(lambda ep: _vcall(ep, 14, (ctypes.c_int, ctypes.c_void_p), 1 if on else 0, None) == 0)   # SetMute

    def _dev_id(self, dev):
        p = ctypes.c_wchar_p()
        if _vcall(dev, 5, (ctypes.POINTER(ctypes.c_wchar_p),), ctypes.byref(p)) != 0: return None        # IMMDevice::GetId
        s = p.value
        try: ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(p, ctypes.c_void_p))
        except Exception: pass
        return s

    def _dev_name(self, dev):
        store = ctypes.c_void_p()
        if _vcall(dev, 4, (ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)), 0, ctypes.byref(store)) != 0 or not store.value:   # OpenPropertyStore(STGM_READ)
            return None
        try:
            key = _PROPKEY(); key.fmtid = GUID(PKEY_FRIENDLY_NAME[0]); key.pid = PKEY_FRIENDLY_NAME[1]
            pv = (ctypes.c_ubyte * 24)()
            if _vcall(store.value, 5, (ctypes.c_void_p, ctypes.c_void_p), ctypes.byref(key), ctypes.byref(pv)) != 0: return None   # IPropertyStore::GetValue
            name = None
            if ctypes.c_uint16.from_buffer(pv, 0).value == 31:        # VT_LPWSTR
                ptr = ctypes.c_void_p.from_buffer(pv, 8).value
                if ptr: name = ctypes.wstring_at(ptr)
            try: ctypes.windll.ole32.PropVariantClear(ctypes.byref(pv))
            except Exception: pass
            return name
        finally:
            _release(store.value)

    def list_devices(self):
        """[(aygıt_kimliği, ad, varsayılan_mı)] — etkin ses çıkış aygıtları"""
        out = []
        if os.name != "nt": return out
        en = _co_create(CLSID_MMDeviceEnumerator, IID_IMMDeviceEnumerator)
        if not en: return out
        coll = ctypes.c_void_p(); default_id = None
        try:
            dev = ctypes.c_void_p()
            if _vcall(en, 4, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)), 0, 1, ctypes.byref(dev)) == 0 and dev.value:
                default_id = self._dev_id(dev.value); _release(dev.value)
            # EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)
            if _vcall(en, 3, (ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)), 0, 1, ctypes.byref(coll)) != 0 or not coll.value:
                return out
            n = ctypes.c_uint32()
            _vcall(coll.value, 3, (ctypes.POINTER(ctypes.c_uint32),), ctypes.byref(n))                  # GetCount
            for i in range(n.value):
                d = ctypes.c_void_p()
                if _vcall(coll.value, 4, (ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)), i, ctypes.byref(d)) != 0 or not d.value: continue   # Item
                try:
                    did = self._dev_id(d.value)
                    if did: out.append((did, self._dev_name(d.value) or did, did == default_id))
                finally:
                    _release(d.value)
        except Exception:
            pass
        finally:
            _release(coll.value); _release(en)
        return out

    def set_default(self, dev_id):
        """Varsayılan ses çıkışını değiştirir (belgelenmemiş IPolicyConfig; tüm roller)."""
        if os.name != "nt": return False
        pc = _co_create(CLSID_PolicyConfigClient, IID_IPolicyConfig)
        if not pc: return False
        try:
            ok = True
            for role in (0, 1, 2):          # eConsole, eMultimedia, eCommunications
                if _vcall(pc, 13, (ctypes.c_wchar_p, ctypes.c_int), dev_id, role) != 0: ok = False   # SetDefaultEndpoint
            return ok
        except Exception:
            return False
        finally:
            _release(pc)

# ---- Wi-Fi: bağlı ağ adı ve sinyal (WLAN API) ----
class _WLAN_IFACE(ctypes.Structure):
    _fields_ = [("guid", GUID), ("desc", ctypes.c_wchar * 256), ("state", ctypes.c_uint32)]

class _DOT11_SSID(ctypes.Structure):
    _fields_ = [("len", ctypes.c_uint32), ("ssid", ctypes.c_ubyte * 32)]

class _WLAN_ASSOC(ctypes.Structure):
    _fields_ = [("ssid", _DOT11_SSID), ("bss", ctypes.c_uint32), ("bssid", ctypes.c_ubyte * 6), ("phy", ctypes.c_uint32),
                ("phyIndex", ctypes.c_uint32), ("quality", ctypes.c_uint32), ("rx", ctypes.c_uint32), ("tx", ctypes.c_uint32)]

class _WLAN_CONN(ctypes.Structure):
    _fields_ = [("state", ctypes.c_uint32), ("mode", ctypes.c_uint32), ("profile", ctypes.c_wchar * 256),
                ("assoc", _WLAN_ASSOC), ("security", ctypes.c_ubyte * 16)]

def wifi_info():
    """(ssid ya da None, sinyal_kalitesi_0_100 ya da None, adaptör_var_mı); WLAN API yoksa None."""
    if os.name != "nt": return None
    try:
        wl = ctypes.windll.wlanapi
        wl.WlanOpenHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_void_p)]
        wl.WlanEnumInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        wl.WlanQueryInterface.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                          ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
        wl.WlanFreeMemory.argtypes = [ctypes.c_void_p]
        wl.WlanCloseHandle.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        h = ctypes.c_void_p(); ver = ctypes.c_uint32()
        if wl.WlanOpenHandle(2, None, ctypes.byref(ver), ctypes.byref(h)) != 0: return None
        try:
            lst = ctypes.c_void_p()
            if wl.WlanEnumInterfaces(h, None, ctypes.byref(lst)) != 0 or not lst.value: return None
            try:
                n = ctypes.c_uint32.from_address(lst.value).value
                if n == 0: return (None, None, False)
                for i in range(n):
                    info = _WLAN_IFACE.from_address(lst.value + 8 + i * ctypes.sizeof(_WLAN_IFACE))
                    size = ctypes.c_uint32(); data = ctypes.c_void_p()
                    rc = wl.WlanQueryInterface(h, ctypes.byref(info.guid), 7, None, ctypes.byref(size), ctypes.byref(data), None)   # current_connection
                    if rc == 0 and data.value:
                        try:
                            c = _WLAN_CONN.from_address(data.value)
                            if c.state == 1:         # wlan_interface_state_connected
                                s = c.assoc.ssid
                                return (bytes(s.ssid[:min(s.len, 32)]).decode("utf-8", "replace"), int(c.assoc.quality), True)
                        finally:
                            wl.WlanFreeMemory(data)
                return (None, None, True)
            finally:
                wl.WlanFreeMemory(lst)
        finally:
            wl.WlanCloseHandle(h, None)
    except Exception:
        return None

# ---- Rahatsız Etmeyin: bildirim afişlerini kapatır/açar ----
_NOTIF_KEY = r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"

_PUSH_KEY = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"

def _win_build():
    try: return int(sys.getwindowsversion().build)
    except Exception: return 0

def dnd_enabled():
    if os.name != "nt": return False
    try:
        import winreg
        if _win_build() >= 22000:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _NOTIF_KEY) as k:
                return winreg.QueryValueEx(k, "NOC_GLOBAL_SETTING_TOASTS_ENABLED")[0] == 0
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PUSH_KEY) as k:
            return winreg.QueryValueEx(k, "ToastEnabled")[0] == 0
    except Exception:
        return False        # değer yoksa bildirimler açık demektir

def set_dnd(on):
    if os.name != "nt": return False
    try:
        import winreg
        key, name = (_NOTIF_KEY, "NOC_GLOBAL_SETTING_TOASTS_ENABLED") if _win_build() >= 22000 else (_PUSH_KEY, "ToastEnabled")
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 0 if on else 1)
        return True
    except Exception:
        return False

# ---- Parlaklık: harici monitörler için DDC/CI (dxva2); dizüstü iç ekranı için WMI (PowerShell) ----
class _PHYS_MON(ctypes.Structure):
    _fields_ = [("h", ctypes.c_void_p), ("desc", ctypes.c_wchar * 128)]

if os.name == "nt":
    _MONENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    try:
        ctypes.windll.user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, _MONENUMPROC, ctypes.c_void_p]
        _dx = ctypes.windll.dxva2
        _dx.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        _dx.GetPhysicalMonitorsFromHMONITOR.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        _dx.GetMonitorBrightness.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)]
        _dx.SetMonitorBrightness.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        _dx.DestroyPhysicalMonitors.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    except Exception:
        pass

def _ddc_each(action):
    """Her fiziksel monitör için action(handle) çağırır; ilk None-olmayan sonucu döner."""
    if os.name != "nt": return None
    mons = []
    cb = _MONENUMPROC(lambda hmon, hdc, rc, data: (mons.append(hmon), 1)[1])
    ctypes.windll.user32.EnumDisplayMonitors(None, None, cb, 0)
    dx = ctypes.windll.dxva2
    for hmon in mons:
        n = ctypes.c_uint32()
        if not dx.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(n)) or n.value == 0: continue
        arr = (_PHYS_MON * n.value)()
        if not dx.GetPhysicalMonitorsFromHMONITOR(hmon, n.value, arr): continue
        try:
            for pm in arr:
                r = action(pm.h)
                if r is not None: return r
        finally:
            dx.DestroyPhysicalMonitors(n.value, arr)
    return None

def ddc_get():
    """(mevcut, min, maks) ya da None"""
    def a(h):
        mn, cur, mx = ctypes.c_uint32(), ctypes.c_uint32(), ctypes.c_uint32()
        if ctypes.windll.dxva2.GetMonitorBrightness(h, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)) and mx.value > mn.value:
            return (cur.value, mn.value, mx.value)
        return None
    try: return _ddc_each(a)
    except Exception: return None

def ddc_set(percent):
    def a(h):
        mn, cur, mx = ctypes.c_uint32(), ctypes.c_uint32(), ctypes.c_uint32()
        dx = ctypes.windll.dxva2
        if dx.GetMonitorBrightness(h, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)) and mx.value > mn.value:
            return bool(dx.SetMonitorBrightness(h, int(mn.value + (mx.value - mn.value) * max(0, min(100, percent)) / 100.0)))
        return None
    try: return bool(_ddc_each(a))
    except Exception: return False

# ---- PowerShell yardımcıları: Wi-Fi/Bluetooth radyoları ve dizüstü parlaklığı ----
def run_ps(script, timeout=25):
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                           capture_output=True, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        return r.stdout
    except Exception:
        return ""

RADIO_PS_HEAD = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) { $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Devices.Radios.Radio, Windows.Devices.Radios, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus, Windows.Devices.Radios, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioState, Windows.Devices.Radios, ContentType = WindowsRuntime] | Out-Null
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
'''

RADIO_PS_SET = r'''
$r = $radios | Where-Object { $_.Kind -eq '@KIND@' } | Select-Object -First 1
if ($r) { Await ($r.SetStateAsync([Windows.Devices.Radios.RadioState]::@STATE@)) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null; Start-Sleep -Milliseconds 400 }
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
'''

RADIO_PS_READ = r'''
$o = @{ wifi = $null; bt = $null; wmi = $null }
foreach ($r in $radios) {
  if ($r.Kind -eq 'WiFi') { $o.wifi = [string]$r.State } elseif ($r.Kind -eq 'Bluetooth') { $o.bt = [string]$r.State }
}
try { $b = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | Select-Object -First 1; if ($b) { $o.wmi = [int]$b.CurrentBrightness } } catch {}
Write-Output ($o | ConvertTo-Json -Compress)
'''

WMI_BRIGHT_PS = r'''
$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Select-Object -First 1
Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{ Timeout = 0; Brightness = @VALUE@ } | Out-Null
'''

def radio_script(kind=None, state=None):
    s = RADIO_PS_HEAD
    if kind: s += RADIO_PS_SET.replace("@KIND@", kind).replace("@STATE@", state)
    return s + RADIO_PS_READ

def parse_radio_output(out):
    """PowerShell çıktısının son JSON satırını sözlüğe çevirir; başarısızsa None."""
    for line in reversed((out or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try: return json.loads(line)
            except Exception: return None
    return None

def radio_on(v):
    """'On' -> True, 'Off'/'Disabled' -> False, diğer -> None"""
    return True if v == "On" else False if v in ("Off", "Disabled") else None
