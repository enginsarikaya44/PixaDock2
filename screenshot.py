"""Ekran görüntüsü yardımcıları (Qt'siz): kayıt klasörü ve dosya adı, Windows bölge seçici.

Bölge seçimi Windows'un kendi Ekran Alıntısı aracıyla yapılır (ms-screenclip:, Win+Shift+S ile aynı); seçilen alan panoya
kopyalanır. Tam ekran görüntüsü Qt ile alınır ve Resimler\\Ekran Görüntüleri klasörüne PNG olarak kaydedilir.
"""
import os
import time


def pictures_dir():
    """Kullanıcının Resimler klasörü (OneDrive'a taşınmışsa da doğru yer: kayıt defterindeki 'My Pictures')."""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                v, _t = winreg.QueryValueEx(k, "My Pictures")
            p = os.path.expandvars(v)
            if p and os.path.isdir(p): return p
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Pictures")


def shots_dir():
    """Windows'un da kullandığı 'Screenshots' alt klasörü."""
    return os.path.join(pictures_dir(), "Screenshots")


def shot_filename(t=None):
    """PixaDock-2026-12-12_17-05-09.png"""
    return time.strftime("PixaDock-%Y-%m-%d_%H-%M-%S.png", time.localtime(t if t is not None else time.time()))


def unique_path(folder, name):
    """Aynı saniyede iki görüntü alınırsa üzerine yazmak yerine -2, -3… ekler."""
    base, ext = os.path.splitext(name); path = os.path.join(folder, name); n = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{base}-{n}{ext}"); n += 1
    return path


REGION_URI = "ms-screenclip:"
