"""Tema çekirdeği (Qt'siz): tema ayarları, renk paleti, QSS dönüştürme ve ölçek hesabı.

Arayüz kodu koyu tema için yazılmıştır (açık renk metinler, beyaz saydam katmanlar, mavi vurgu). Bu modül aynı
renkleri seçili temaya (koyu/açık, vurgu rengi, saydamlık) çevirir; böylece her pencerenin stilini ayrı ayrı
yeniden yazmaya gerek kalmaz.
"""
import colorsys
import os
import re
from .i18n import tr

DEFAULT_ACCENT = "#2f86e0"
DEFAULT_THEME = {"mode": "dark", "accent": DEFAULT_ACCENT, "accent_system": False, "opacity": 93, "blur": "none"}
MODES = ("dark", "light", "auto")
BLURS = ("none", "acrylic", "mica")
OPACITY_MIN, OPACITY_MAX = 35, 100
SCALE_MIN, SCALE_MAX, SCALE_DEFAULT = 70, 200, 100
ACCENT_PRESETS = [(tr("Mavi"), "#2f86e0"), (tr("Mor"), "#7a5af8"), (tr("Pembe"), "#e8508a"), (tr("Kırmızı"), "#e5484d"),
                  (tr("Turuncu"), "#f08a24"), (tr("Yeşil"), "#1fa971"), (tr("Turkuaz"), "#14a8a8"), (tr("Gri"), "#6b7785")]
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


# ----------------------------------------------------------------------------- ayarları doğrulama
def valid_hex(c):
    return isinstance(c, str) and bool(_HEX.match(c.strip()))


def normalize_theme(t):
    """Bozuk/eksik değerleri güvenli varsayılanlara çevirir (dışarıdan içe aktarılan ayarlar için de)."""
    t = t if isinstance(t, dict) else {}
    out = dict(DEFAULT_THEME)
    if t.get("mode") in MODES: out["mode"] = t["mode"]
    if valid_hex(t.get("accent")): out["accent"] = t["accent"].strip().lower()
    out["accent_system"] = bool(t.get("accent_system", False))
    try: out["opacity"] = max(OPACITY_MIN, min(OPACITY_MAX, int(t.get("opacity", DEFAULT_THEME["opacity"]))))
    except (TypeError, ValueError): pass
    if t.get("blur") in BLURS: out["blur"] = t["blur"]
    return out


def normalize_scale(v):
    try: return max(SCALE_MIN, min(SCALE_MAX, int(round(float(v)))))
    except (TypeError, ValueError): return SCALE_DEFAULT


def scaled(n, pct):
    """n piksel değerini %pct ölçeğine çevirir (en az 1)."""
    return max(1, int(round(n * normalize_scale(pct) / 100.0)))


# ----------------------------------------------------------------------------- renk yardımcıları
def hex_to_rgb(h):
    h = h.strip().lstrip("#")
    if len(h) == 3: h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(r, g, b):
    return "#%02x%02x%02x" % (max(0, min(255, int(round(r)))), max(0, min(255, int(round(g)))), max(0, min(255, int(round(b)))))


def _shift(hexc, dl):
    r, g, b = (x / 255.0 for x in hex_to_rgb(hexc))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l + dl)), s)
    return rgb_to_hex(r * 255, g * 255, b * 255)


def lighten(hexc, amount): return _shift(hexc, amount)
def darken(hexc, amount): return _shift(hexc, -amount)


def luminance(hexc):
    """Göreli parlaklık (0 = siyah, 1 = beyaz) — WCAG formülü."""
    def lin(c):
        c /= 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = hex_to_rgb(hexc)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ----------------------------------------------------------------------------- sistem teması / vurgu rengi
def system_prefers_light():
    """Windows 'uygulamalar için açık tema' seçili mi? (bilinmiyorsa False = koyu)"""
    if os.name != "nt": return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 1
    except Exception:
        return False


def system_accent():
    """Windows vurgu rengi '#rrggbb' ya da None."""
    if os.name != "nt": return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as k:
            v = int(winreg.QueryValueEx(k, "AccentColor")[0]) & 0xFFFFFFFF      # 0xAABBGGRR
        return rgb_to_hex(v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
    except Exception:
        return None


# ----------------------------------------------------------------------------- palet
def make_palette(theme, light_hint=None, accent_hint=None):
    """Seçili temadan (normalize edilmiş) renk paleti üretir.
    light_hint/accent_hint: 'auto' mod ve 'Windows vurgu rengi' için sistemden okunan değerler (test için dışarıdan verilebilir)."""
    t = normalize_theme(theme)
    light = (t["mode"] == "light") or (t["mode"] == "auto" and (system_prefers_light() if light_hint is None else bool(light_hint)))
    accent = t["accent"]
    if t["accent_system"]:
        sysacc = system_accent() if accent_hint is None else accent_hint
        if valid_hex(sysacc): accent = sysacc.lower()
    alpha = int(round(t["opacity"] / 100.0 * 255))
    p = {"mode": "light" if light else "dark", "accent": accent, "alpha": alpha, "blur": t["blur"], "opacity": t["opacity"]}
    if accent == DEFAULT_ACCENT and not light:                                      # varsayılan koyu tema: özgün renkler aynen
        p["accent_hi"], p["accent_lo"], p["link"] = "#4da3ff", "#2f6fd6", "#7cc2ff"
    else:
        p["accent_hi"] = lighten(accent, 0.12 if not light else 0.06)
        p["accent_lo"] = darken(accent, 0.10)
        p["link"] = darken(accent, 0.12) if light else lighten(accent, 0.30)       # bağlantı/vurgulu metin
    p["focus"] = (120, 190, 255) if (accent == DEFAULT_ACCENT and not light) else hex_to_rgb(p["accent_hi"] if not light else p["accent"])
    p["accent_text"] = "#ffffff" if contrast(accent, "#ffffff") >= 3.0 else "#10202e"
    if light:
        p.update(bg_top=(250, 251, 254), bg_bottom=(233, 237, 244), border=(0, 0, 0, 42), fg="#17202b", fg2="#4a5666", fg3="#778294",
                 ov=(0, 0, 0), ov_scale=0.72, menu_bg="#ffffff", glyph="#2a3441", fg_strong="#0b121b")
    else:
        p.update(bg_top=(32, 38, 50), bg_bottom=(16, 20, 28), border=(255, 255, 255, 50), fg="#eef2f7", fg2="#aab6c4", fg3="#8fa0b5",
                 ov=(255, 255, 255), ov_scale=1.0, menu_bg="#1d222b", glyph="#f4f7fb", fg_strong="#ffffff")
    return p


def overlay_rgba(pal, alpha):
    """Koyu temada beyaz, açık temada siyah saydam katman (hover, ayraç, kenarlık) — (r, g, b, a)."""
    r, g, b = pal["ov"]
    return (r, g, b, max(0, min(255, int(round(alpha * pal["ov_scale"])))))


# ----------------------------------------------------------------------------- renk/QSS dönüştürme
_TEXT_STRONG = {"#ffffff"}                                               # koyu zeminde vurgulu (saf beyaz) metin
_TEXT_LIGHT = {"#eef2f7", "#e8edf3", "#f4f7fb"}                           # koyu zeminde birincil metin/glif
_TEXT_SECOND = {"#aab6c4"}
_TEXT_DIM = {"#8fa0b5"}
_LINK = {"#7cc2ff", "#9bd0ff", "#78beff"}
_ACCENT = {"#2f86e0"}
_ACCENT_HI = {"#4da3ff", "#5aaeff", "#6bb8ff"}
_ACCENT_LO = {"#2f6fd6", "#1d5fd8"}
_HEX_RE = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b")
_RGBA_RE = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,\s*([\d.]+)\s*)?\)")


def map_color(spec, pal, strict=False):
    """Tek bir '#rrggbb' rengini temaya çevirir. strict=True (ikon glifleri): yalnızca '#f4f7fb' glif rengi dönüşür,
    renkli zemin üzerindeki beyaz glifler (ör. '#ffffff') korunur. Değer değişmiyorsa özgün yazım aynen korunur."""
    c = spec.strip().lower()
    if len(c) == 4: c = "#" + "".join(ch * 2 for ch in c[1:])
    if strict:
        return pal["glyph"] if c == "#f4f7fb" and pal["glyph"].lower() != c else spec
    if c == "#fffffe": res = "#ffffff"                                    # "her zaman beyaz" işareti (renkli zemin üstü metin)
    elif c in _TEXT_STRONG: res = pal["fg_strong"]
    elif c in _TEXT_LIGHT: res = pal["fg"]
    elif c in _TEXT_SECOND: res = pal["fg2"]
    elif c in _TEXT_DIM: res = pal["fg3"]
    elif c in _LINK: res = pal["link"]
    elif c in _ACCENT: res = pal["accent"]
    elif c in _ACCENT_HI: res = pal["accent_hi"]
    elif c in _ACCENT_LO: res = pal["accent_lo"]
    elif c == "#1d222b": res = pal["menu_bg"]
    else: return spec
    return spec if (res.lower() == c and c != "#fffffe") else res


def themed_qss(qss, pal):
    """Koyu tema için yazılmış bir QSS metnini paletteki renklere çevirir."""
    if not qss: return qss
    def hexsub(m): return map_color(m.group(0), pal)
    def rgbasub(m):
        r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3)); a = m.group(4)
        if (r, g, b) == (255, 255, 255) and a is not None:                 # beyaz saydam katman
            ar, ag, ab, aa = overlay_rgba(pal, float(a)); return f"rgba({ar},{ag},{ab},{aa})"
        if (r, g, b) == (120, 190, 255) and a is not None:                 # odak kenarlığı
            ar, ag, ab = pal["focus"]; return f"rgba({ar},{ag},{ab},{a})"
        return m.group(0)
    out = _RGBA_RE.sub(rgbasub, qss)
    return _HEX_RE.sub(hexsub, out)
