"""Düşük seviye Windows yardımcıları: tuş gönderme, süreç başlatma, AppBar yapıları."""
import ctypes
import os
import subprocess


# -----------------------------------------------------------

user32 = ctypes.windll.user32 if os.name == "nt" else None

def combo(*vks):
    if user32:
        for v in vks: user32.keybd_event(v, 0, 0, 0)
        for v in reversed(vks): user32.keybd_event(v, 0, 2, 0)

def press(vk): combo(vk)

def run(cmd): subprocess.Popen(cmd, shell=True)

def open_path(p):
    try: os.startfile(p)
    except Exception:
        try: subprocess.Popen(["explorer.exe", p])
        except Exception: pass

VK_MUTE, VK_VOL_DOWN, VK_VOL_UP = 0xAD, 0xAE, 0xAF

VK_NEXT, VK_PREV, VK_PLAY = 0xB0, 0xB1, 0xB3

VK_WIN, VK_K = 0x5B, 0x4B

# ---- Windows AppBar (çalışma alanı ayırma) ----
class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("hWnd", ctypes.c_void_p), ("uCallbackMessage", ctypes.c_uint32),
                ("uEdge", ctypes.c_uint32), ("rc", RECT), ("lParam", ctypes.c_ssize_t)]

class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_uint32)]

ABM_NEW, ABM_REMOVE, ABM_QUERYPOS, ABM_SETPOS = 0, 1, 2, 3

ABE_TOP, ABE_BOTTOM = 1, 3

shell32 = None
if os.name == "nt":
    shell32 = ctypes.windll.shell32
    shell32.SHAppBarMessage.argtypes = [ctypes.c_uint32, ctypes.POINTER(APPBARDATA)]
    shell32.SHAppBarMessage.restype = ctypes.c_size_t
    user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]


def launch_target(path, args="", cwd=""):
    """Dosya/klasör/uygulamayı açar; kısayoldan gelen komut satırı argümanlarını ve çalışma klasörünü uygular.
    Çalışma klasörü boşsa ve hedef bir program ise programın kendi klasörü kullanılır (Gezgin'in davranışı)."""
    if not cwd and os.path.isfile(path) and path.lower().endswith((".exe", ".bat", ".cmd", ".com")):
        cwd = os.path.dirname(path)
    try:
        if args or cwd: os.startfile(path, "open", args or "", cwd or None)
        else: os.startfile(path)
    except TypeError:                      # Python < 3.10: startfile argüman almaz
        try: subprocess.Popen(('"%s" %s' % (path, args or "")).strip(), shell=True, cwd=cwd or None)
        except Exception: open_path(path)
    except Exception:
        open_path(path)

