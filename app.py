"""Uygulama giriş noktası: tek kopya kilidi, hata günlüğü, QApplication ve kabuğun (çubuk/çubukların) başlatılması."""
import ctypes
import faulthandler
import os
import subprocess
import sys
from PyQt6.QtWidgets import QApplication
from .config import DATA_DIR, FROZEN, HERE
from .autostart import migrate_autostart
from .shell import Shell
from .util import crash
from .i18n import tr


MUTEX_NAME = "PixaDockSingleInstance"
_MUTEX = {"h": None}


def restart_command(frozen=None, executable=None, argv=None):
    """Programı aynı biçimde yeniden başlatacak komut (.exe, betik ya da python -m pixadock)."""
    frozen = FROZEN if frozen is None else frozen
    exe = sys.executable if executable is None else executable
    argv = list(sys.argv if argv is None else argv)
    if frozen: return [exe] + argv[1:]
    pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pw): exe = pw                                  # konsol penceresi açılmasın
    a0 = os.path.abspath(argv[0]) if argv and argv[0] else ""
    if not a0 or a0.endswith("__main__.py") or a0 == "-m": return [exe, "-m", "pixadock"] + argv[1:]
    return [exe, a0] + argv[1:]


def restart():
    """Tek kopya kilidini bırakır, yeni bir kopya başlatır ve bu kopyayı kapatır (dil değişikliği gibi durumlar için)."""
    if os.name == "nt" and _MUTEX["h"]:
        try:
            k32 = ctypes.WinDLL("kernel32"); k32.CloseHandle.argtypes = [ctypes.c_void_p]; k32.CloseHandle(_MUTEX["h"])
        except Exception:
            pass
        _MUTEX["h"] = None
    try:
        flags = (0x00000008 | 0x00000200) if os.name == "nt" else 0       # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(restart_command(), cwd=HERE, close_fds=True, creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        crash(*sys.exc_info()); return
    QApplication.quit()


def main():
    sys.excepthook = crash
    if os.name == "nt":
        _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _k32.CreateMutexW.restype = ctypes.c_void_p
        _k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        _mutex = _k32.CreateMutexW(None, False, MUTEX_NAME)
        if ctypes.get_last_error() == 183: sys.exit(0)           # ERROR_ALREADY_EXISTS: zaten çalışıyor
        _MUTEX["h"] = _mutex
    try:
        _fh = open(os.path.join(DATA_DIR, "native_crash.log"), "a")     # yerel çökme olursa Python yığın izi buraya yazılır
        faulthandler.enable(_fh)
    except Exception:
        pass
    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        shell = Shell()                      # ayarlar, ortak pencereler, tema/ölçek ve çubuk(lar)
        shell.restart_hook = restart
        migrate_autostart()                  # eski adla (TaskbarDock) kaydedilmiş başlangıç girdisini yeni ada taşı
        shell.start_services()
        app.aboutToQuit.connect(shell.shutdown)
        code = app.exec()
    except Exception:
        crash(*sys.exc_info())
        try: input(tr("Hata oluştu. Kapatmak için Enter'a bas..."))   # .exe (konsolsuz) çalışırken input yok
        except Exception: pass
        code = 1
    sys.exit(code)
