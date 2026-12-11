"""Pencere arka plan efektleri (Windows): Akrilik (bulanıklık) ve Mica. Yalnızca ctypes kullanır (Qt'siz).

Tüm çağrılar korumalıdır: desteklenmeyen sürümde ya da hata durumunda efekt sessizce uygulanmaz.
Bu efektler Windows'un belgelenmemiş/yeni API'lerine dayanır; Windows güncellemeleriyle davranışı değişebilir.
"""
import ctypes
import os
import sys

BUILD_ACRYLIC = 17134        # Windows 10 1803: akrilik (SetWindowCompositionAttribute)
BUILD_WIN11 = 22000          # Windows 11: DWM pencere köşesi/kenarlığı ayarları
BUILD_MICA = 22621           # Windows 11 22H2: sistem arka plan türü (Mica)

ACCENT_DISABLED, ACCENT_ENABLE_BLURBEHIND, ACCENT_ENABLE_ACRYLIC = 0, 3, 4
WCA_ACCENT_POLICY = 19
DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWA_BORDER_COLOR, DWMWA_SYSTEMBACKDROP_TYPE = 20, 33, 34, 38
DWMWCP_DONOTROUND = 1
DWMWA_COLOR_NONE = 0xFFFFFFFE
BACKDROP_NONE, BACKDROP_MICA = 1, 2


class _ACCENT_POLICY(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint32), ("AnimationId", ctypes.c_int)]


class _WCAD(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


class _MARGINS(ctypes.Structure):
    _fields_ = [("l", ctypes.c_int), ("r", ctypes.c_int), ("t", ctypes.c_int), ("b", ctypes.c_int)]


def win_build():
    try: return int(sys.getwindowsversion().build)
    except Exception: return 0


def effective_mode(mode, build=None):
    """İstenen efektin bu Windows sürümünde gerçekte hangisine döneceği: 'none' | 'acrylic' | 'mica'."""
    b = win_build() if build is None else build
    if mode == "mica": return "mica" if b >= BUILD_MICA else ("acrylic" if b >= BUILD_ACRYLIC else "none")
    if mode == "acrylic": return "acrylic" if b >= BUILD_ACRYLIC else "none"
    return "none"


def gradient_color(rgb, alpha):
    """(r, g, b) + alfa -> Windows'un beklediği 0xAABBGGRR tamsayısı."""
    r, g, b = (max(0, min(255, int(x))) for x in rgb); a = max(0, min(255, int(alpha)))
    return (a << 24) | (b << 16) | (g << 8) | r


def tint_alpha(opacity):
    """Saydamlık yüzdesinden (35-100) akrilik renk katmanının alfa değeri (0x30-0xCC)."""
    o = max(35, min(100, int(opacity)))
    return int(0x30 + (o - 35) / 65.0 * (0xCC - 0x30))


def _set_accent(hwnd, state, color):
    pol = _ACCENT_POLICY(state, 0, color, 0)
    data = _WCAD(WCA_ACCENT_POLICY, ctypes.cast(ctypes.byref(pol), ctypes.c_void_p), ctypes.sizeof(pol))
    f = ctypes.windll.user32.SetWindowCompositionAttribute
    f.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WCAD)]
    return bool(f(hwnd, ctypes.byref(data)))


def _dwm_set(hwnd, attr, value, unsigned=False):
    v = ctypes.c_uint(value) if unsigned else ctypes.c_int(value)
    f = ctypes.windll.dwmapi.DwmSetWindowAttribute
    f.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    return f(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0


def _extend_frame(hwnd, on):
    m = _MARGINS(-1, -1, -1, -1) if on else _MARGINS(0, 0, 0, 0)
    f = ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea
    f.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MARGINS)]
    return f(hwnd, ctypes.byref(m)) == 0


def reset_frame(hwnd):
    """Windows 11'in çerçevesiz pencereye kendi çizdiği yuvarlak köşeyi ve 1 px kenarlığı kapatır.
    Bunlar bizim çizdiğimiz yuvarlak panelin dışında koyu bir 'kare iz' bırakıyordu."""
    if os.name != "nt" or not hwnd or win_build() < BUILD_WIN11: return
    try:
        _dwm_set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)
        _dwm_set(hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE, unsigned=True)
    except Exception:
        pass


def clear(hwnd):
    """Pencereden bulanıklık/Mica efektini ve onların bıraktığı çerçeve ayarlarını kaldırır."""
    if os.name != "nt" or not hwnd: return
    try:
        _set_accent(hwnd, ACCENT_DISABLED, 0)
        if win_build() >= BUILD_MICA: _dwm_set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, BACKDROP_NONE)
        _extend_frame(hwnd, False)
    except Exception:
        pass
    reset_frame(hwnd)


def apply(hwnd, mode, tint_rgb=(16, 20, 28), opacity=93, dark=True):
    """Efekti uygular; gerçekte uygulanan modu ('none' | 'acrylic' | 'mica') döner. Önce önceki efektin
    izleri temizlenir (Mica'dan Akrilik'e geçerken arka plan türü kalmasın diye)."""
    eff = effective_mode(mode)
    if os.name != "nt" or not hwnd: return "none"
    clear(hwnd)
    if eff == "none": return "none"
    try:
        if eff == "mica":
            _dwm_set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1 if dark else 0)
            ok = _dwm_set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, BACKDROP_MICA)
            # Çerçeve istemci alanına genişletilmez: çerçevesiz saydam pencerelerde boyanmayan yerleri siyah bırakıyordu.
            reset_frame(hwnd)
            return "mica" if ok else "none"
        ok = _set_accent(hwnd, ACCENT_ENABLE_ACRYLIC, gradient_color(tint_rgb, tint_alpha(opacity)))
        reset_frame(hwnd)
        return "acrylic" if ok else "none"
    except Exception:
        return "none"
