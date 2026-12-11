"""'Windows ile başlat' (kayıt defteri Run anahtarı)."""
import os
import sys
from .config import (FROZEN, HERE)
from .util import crash


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "PixaDock"
LEGACY_VALUE_NAME = "TaskbarDock"

def _autostart_cmd():
    if FROZEN: return '"%s"' % sys.executable
    pw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")      # konsol penceresi açılmasın
    return '"%s" "%s"' % (pw if os.path.exists(pw) else sys.executable, os.path.join(HERE, "pixadock.py"))

def autostart_enabled():
    if os.name != "nt": return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, VALUE_NAME)
        return True
    except Exception:
        return False

def _set_autostart(on):
    if os.name != "nt": return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on: winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, _autostart_cmd())
            else:
                try: winreg.DeleteValue(k, VALUE_NAME)
                except FileNotFoundError: pass
    except Exception:
        crash(*sys.exc_info())


def migrate_autostart():
    """Program eskiden "TaskbarDock" adıyla başlangıca eklendiyse kaydı yeni ada ve yeni komuta taşır."""
    if os.name != "nt": return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as k:
            try: winreg.QueryValueEx(k, LEGACY_VALUE_NAME)
            except FileNotFoundError: return False
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, _autostart_cmd())
            winreg.DeleteValue(k, LEGACY_VALUE_NAME)
        return True
    except Exception:
        return False
