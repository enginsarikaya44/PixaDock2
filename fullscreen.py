"""Tam ekran / oyun algılama (Qt'siz).

Ön plandaki pencere bulunduğu monitörü tamamen kaplıyorsa (çerçevesiz tam ekran oyunlar, video oynatıcılar, sunumlar)
ya da Windows "Direct3D tam ekran / sunum modu" bildiriyorsa o monitör "tam ekranda" sayılır. Masaüstü ve görev
çubuğu gibi kabuk pencereleri ile PixaDock'un kendi pencereleri sayılmaz.
"""
import ctypes
import os

# Masaüstü, Windows görev çubuğu ve kabuk pencereleri: ekranı kaplasalar da "tam ekran uygulama" değildir
SHELL_CLASSES = {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd", "windows.ui.core.corewindow",
                 "xamlexplorerhostislandwindow", "multitaskingviewframe", "foregroundstaging", "#32769"}

# SHQueryUserNotificationState: 3 = D3D tam ekran (oyun), 4 = sunum modu
QUNS_D3D_FULLSCREEN, QUNS_PRESENTATION = 3, 4


def is_shell_class(name):
    return (name or "").strip().lower() in SHELL_CLASSES


def covers(win, mon, tolerance=1):
    """win ve mon: (sol, üst, sağ, alt). Pencere monitörü (birkaç piksel payla) tamamen kaplıyor mu?"""
    if not win or not mon: return False
    return (win[0] <= mon[0] + tolerance and win[1] <= mon[1] + tolerance and
            win[2] >= mon[2] - tolerance and win[3] >= mon[3] - tolerance)


def decide(state, cls_name, own, win_rect, mon_rect, framed_maximized=False):
    """Saf karar: ön plandaki pencere bilgisinden 'bu monitör tam ekranda mı?'.
    framed_maximized: başlık çubuklu, ekranı kaplayan sıradan bir büyütülmüş pencere (Windows görev çubuğu gizliyken
    büyütülen pencereler monitörü kaplar ama tam ekran sayılmaz)."""
    if own or is_shell_class(cls_name): return False
    if state in (QUNS_D3D_FULLSCREEN, QUNS_PRESENTATION): return True
    if framed_maximized: return False
    return covers(win_rect, mon_rect)


if os.name == "nt":
    from ctypes import wintypes

    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class _MONINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", ctypes.c_uint32)]

    _u = ctypes.WinDLL("user32", use_last_error=True)
    _u.GetForegroundWindow.restype = wintypes.HWND
    _u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(_RECT)]
    _u.GetClassNameW.argtypes = [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int]
    _u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _u.MonitorFromWindow.argtypes = [wintypes.HWND, ctypes.c_uint32]
    _u.MonitorFromWindow.restype = ctypes.c_void_p
    _u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONINFO)]
    _u.IsWindowVisible.argtypes = [wintypes.HWND]
    _u.IsIconic.argtypes = [wintypes.HWND]
    _u.IsZoomed.argtypes = [wintypes.HWND]
    _u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _u.GetWindowLongW.restype = ctypes.c_long

WS_CAPTION = 0x00C00000


def _notification_state():
    try:
        st = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(st)) == 0: return st.value
    except Exception:
        pass
    return 0


def monitor_of(hwnd):
    """Pencerenin bulunduğu monitörün tutamacı (int) ya da None."""
    if os.name != "nt" or not hwnd: return None
    try: return _u.MonitorFromWindow(hwnd, 2) or None          # MONITOR_DEFAULTTONEAREST
    except Exception: return None


def fullscreen_monitor():
    """Ön planda tam ekran bir uygulama varsa onun monitör tutamacı, yoksa None."""
    if os.name != "nt": return None
    try:
        hwnd = _u.GetForegroundWindow()
        if not hwnd or not _u.IsWindowVisible(hwnd) or _u.IsIconic(hwnd): return None
        buf = ctypes.create_unicode_buffer(128); _u.GetClassNameW(hwnd, buf, 128)
        pid = wintypes.DWORD(0); _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        r = _RECT()
        if not _u.GetWindowRect(hwnd, ctypes.byref(r)): return None
        hmon = _u.MonitorFromWindow(hwnd, 2)
        mi = _MONINFO(); mi.cbSize = ctypes.sizeof(mi)
        if not hmon or not _u.GetMonitorInfoW(hmon, ctypes.byref(mi)): return None
        m = mi.rcMonitor
        style = _u.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF                       # GWL_STYLE
        framed_max = bool(_u.IsZoomed(hwnd)) and (style & WS_CAPTION) == WS_CAPTION
        full = decide(_notification_state(), buf.value, pid.value == os.getpid(),
                      (r.left, r.top, r.right, r.bottom), (m.left, m.top, m.right, m.bottom), framed_max)
        return hmon if full else None
    except Exception:
        return None
