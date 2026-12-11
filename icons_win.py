"""Windows dosya/kısayol/Mağaza uygulaması ikonları (SHGetFileInfo, ExtractIconEx, AppsFolder)."""
import ctypes
import os
import shutil
from PyQt6.QtCore import QFileInfo
from PyQt6.QtGui import (QIcon, QImage, QPixmap)
from PyQt6.QtWidgets import QFileIconProvider
from .lnk import parse_lnk
from .winapi import (shell32, user32)


class SHFILEINFOW(ctypes.Structure):
    _fields_ = [
        ("hIcon", ctypes.c_void_p),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", ctypes.c_uint32),
        ("szDisplayName", ctypes.c_wchar * 260),
        ("szTypeName", ctypes.c_wchar * 80),
    ]

SHGFI_ICON = 0x000000100

SHGFI_LARGEICON = 0x000000000

if os.name == "nt":
    try:
        shell32.SHGetFileInfoW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        shell32.SHGetFileInfoW.restype = ctypes.c_size_t
        user32.DestroyIcon.argtypes = [ctypes.c_void_p]
        user32.DestroyIcon.restype = ctypes.c_bool
    except Exception:
        pass

# ---- HICON -> QPixmap (PyQt6'da QPixmap.fromWinHICON yok; Qt'nin ok işaretli yedek ikonuna düşmemek için elle çeviriyoruz) ----
class _BITMAP(ctypes.Structure):
    _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                ("bmWidthBytes", ctypes.c_long), ("bmPlanes", ctypes.c_ushort), ("bmBitsPixel", ctypes.c_ushort),
                ("bmBits", ctypes.c_void_p)]

class _BMIH(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", ctypes.c_ushort), ("biBitCount", ctypes.c_ushort), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]

class _ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", ctypes.c_int), ("xHotspot", ctypes.c_uint32), ("yHotspot", ctypes.c_uint32),
                ("hbmMask", ctypes.c_void_p), ("hbmColor", ctypes.c_void_p)]

gdi32 = ctypes.windll.gdi32 if os.name == "nt" else None

if os.name == "nt":
    try:
        user32.GetIconInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.GetDC.argtypes = [ctypes.c_void_p]; user32.GetDC.restype = ctypes.c_void_p
        user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        gdi32.GetObjectW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint,
                                    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
        gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    except Exception:
        pass

def hicon_to_pixmap(hicon):
    if os.name != "nt" or not hicon: return None
    ii = _ICONINFO()
    if not user32.GetIconInfo(hicon, ctypes.byref(ii)): return None
    hdc = None
    try:
        if not ii.hbmColor: return None
        bm = _BITMAP(); gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(bm), ctypes.byref(bm))
        w, h = int(bm.bmWidth), int(bm.bmHeight)
        if w <= 0 or h <= 0: return None
        bmi = _BMIH(); bmi.biSize = ctypes.sizeof(bmi); bmi.biWidth = w; bmi.biHeight = -h
        bmi.biPlanes = 1; bmi.biBitCount = 32; bmi.biCompression = 0
        hdc = user32.GetDC(None)
        buf = ctypes.create_string_buffer(w * h * 4)
        if not gdi32.GetDIBits(hdc, ii.hbmColor, 0, h, buf, ctypes.byref(bmi), 0): return None
        raw = bytearray(buf.raw)
        if not any(raw[3::4]):   # eski tip ikonlarda alfa kanalı yok -> maskeden üret
            ok = False
            if ii.hbmMask:
                mbuf = ctypes.create_string_buffer(w * h * 4)
                if gdi32.GetDIBits(hdc, ii.hbmMask, 0, h, mbuf, ctypes.byref(bmi), 0):
                    m = mbuf.raw
                    for i in range(w * h): raw[i * 4 + 3] = 0 if m[i * 4] else 255
                    ok = True
            if not ok: raw[3::4] = b"\xff" * (w * h)
        img = QImage(bytes(raw), w, h, w * 4, QImage.Format.Format_ARGB32).copy()
        return QPixmap.fromImage(img)
    except Exception:
        return None
    finally:
        if hdc: user32.ReleaseDC(None, hdc)
        if ii.hbmColor: gdi32.DeleteObject(ii.hbmColor)
        if ii.hbmMask: gdi32.DeleteObject(ii.hbmMask)

SHGFI_PIDL = 0x000000008

_shell32_pidl = None

if os.name == "nt":
    try:
        shell32.ExtractIconExW.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
        shell32.ExtractIconExW.restype = ctypes.c_uint
        shell32.SHParseDisplayName.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong, ctypes.c_void_p]
        shell32.SHParseDisplayName.restype = ctypes.c_long
        ctypes.windll.ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        _shell32_pidl = ctypes.WinDLL("shell32")     # PIDL alan ayrı bir SHGetFileInfoW bağlaması
        _shell32_pidl.SHGetFileInfoW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        _shell32_pidl.SHGetFileInfoW.restype = ctypes.c_size_t
    except Exception:
        _shell32_pidl = None

def extract_icon_from(path, index=0):
    if os.name != "nt" or not path: return None
    if not os.path.exists(path):
        path = shutil.which(path) or path
        if not os.path.exists(path): return None
    large = ctypes.c_void_p()
    try:
        n = shell32.ExtractIconExW(path, int(index), ctypes.byref(large), None, 1)
        if n and large.value:
            pm = hicon_to_pixmap(large.value); user32.DestroyIcon(large.value); return pm
    except Exception:
        pass
    return None

def _shell_pixmap(target):
    try:
        sfi = SHFILEINFOW()
        res = shell32.SHGetFileInfoW(target, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON)
        if res and sfi.hIcon:
            pm = hicon_to_pixmap(sfi.hIcon); user32.DestroyIcon(sfi.hIcon); return pm
    except Exception:
        pass
    return None

def lnk_pixmap(path):
    info = parse_lnk(path)
    if not info: return None
    ico, idx, tgt = info["icon"], info["index"], info["target"]
    if ico:
        pm = extract_icon_from(ico, idx)
        if pm is not None and not pm.isNull(): return pm
    if tgt and os.path.exists(tgt):
        if tgt.lower().endswith(".exe"):
            pm = extract_icon_from(tgt, 0)
            if pm is not None and not pm.isNull(): return pm
        pm = _shell_pixmap(tgt)            # hedef .lnk olmadığı için ok işareti yok
        if pm is not None and not pm.isNull(): return pm
    return None

_appsfolder_cache = {}

def appsfolder_icon(appid):
    """Mağaza / paketli uygulamaların gerçek ikonu (shell:AppsFolder\\AUMID)."""
    if appid in _appsfolder_cache: return _appsfolder_cache[appid]
    ic = None
    if os.name == "nt" and _shell32_pidl is not None:
        pidl = ctypes.c_void_p()
        try:
            if shell32.SHParseDisplayName("shell:AppsFolder\\" + appid, None, ctypes.byref(pidl), 0, None) == 0 and pidl.value:
                sfi = SHFILEINFOW()
                res = _shell32_pidl.SHGetFileInfoW(pidl, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON | SHGFI_PIDL)
                if res and sfi.hIcon:
                    pm = hicon_to_pixmap(sfi.hIcon); user32.DestroyIcon(sfi.hIcon)
                    if pm is not None and not pm.isNull(): ic = QIcon(pm)
        except Exception:
            ic = None
        finally:
            if pidl.value:
                try: ctypes.windll.ole32.CoTaskMemFree(pidl)
                except Exception: pass
    _appsfolder_cache[appid] = ic
    return ic

_file_icon_cache = {}

_file_prov_instance = None

def get_file_icon(path):
    """Verilen dosya/klasör/kısayol (.lnk, .exe vb.) için orijinal Windows simgesini döner."""
    global _file_prov_instance
    if not path: return None
    path = os.path.normpath(path)
    if path in _file_icon_cache:
        return _file_icon_cache[path]
    if path.lower().endswith(".lnk"):          # kabuğun/Qt'nin ok işaretli .lnk ikonunu hiç kullanma
        pm = lnk_pixmap(path)
        ic = QIcon(pm) if (pm is not None and not pm.isNull()) else None
        _file_icon_cache[path] = ic
        return ic

    target = path
    if not os.path.exists(target) and target.lower().endswith(".exe"):
        w = shutil.which(target)
        if w: target = w

    # 1. Windows Shell SHGetFileInfoW
    if os.name == "nt" and os.path.exists(target):
        try:
            sfi = SHFILEINFOW()
            res = shell32.SHGetFileInfoW(target, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), SHGFI_ICON | SHGFI_LARGEICON)
            if res and sfi.hIcon:
                pm = hicon_to_pixmap(sfi.hIcon)
                user32.DestroyIcon(sfi.hIcon)
                if pm is not None and not pm.isNull() and pm.width() > 0:
                    ic = QIcon(pm)
                    _file_icon_cache[path] = ic
                    return ic
        except Exception:
            pass

    # 2. QFileIconProvider yedeği
    try:
        if _file_prov_instance is None:
            _file_prov_instance = QFileIconProvider()
        fi = QFileInfo(target)
        if fi.exists() and not target.lower().endswith(".lnk"):   # Qt'nin .lnk ikonu ok işaretli olur
            ic = _file_prov_instance.icon(fi)
            if not ic.isNull():
                _file_icon_cache[path] = ic
                return ic
    except Exception:
        pass

    return None


_loc_icon_cache = {}
def icon_from_location(path, index=0):
    """Kısayolun özel ikon konumundan (dosya + indeks) QIcon üretir; bulunamazsa None."""
    key = (path, int(index or 0))
    if key not in _loc_icon_cache:
        pm = extract_icon_from(path, key[1])
        _loc_icon_cache[key] = QIcon(pm) if (pm is not None and not pm.isNull()) else None
    return _loc_icon_cache[key]

