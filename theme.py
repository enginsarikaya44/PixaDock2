"""Ortak stiller, geçerli tema/ölçek durumu ve stil yardımcıları (Qt'siz).

Arayüz kodu koyu tema renkleriyle yazılır; `ss(widget, qss)` stili geçerli temaya çevirerek uygular ve özgün metni
saklar, böylece tema değişince `restyle()` tüm stilleri yeniden uygulayabilir.
"""
from . import theme_core as tc

_state = {"pal": tc.make_palette(tc.DEFAULT_THEME), "scale": tc.SCALE_DEFAULT, "assets": {}}


def pal():
    return _state["pal"]


def set_theme(theme):
    """Tema ayarlarından (normalize edilir) paleti yeniden üretir ve geçerli yapar."""
    _state["pal"] = tc.make_palette(theme); return _state["pal"]


def scale_pct():
    return _state["scale"]


def set_scale(pct):
    _state["scale"] = tc.normalize_scale(pct); return _state["scale"]


def px(n):
    """Geçerli ölçeğe göre piksel değeri (yalnızca çubuk ve ikonlar için kullanılır)."""
    return tc.scaled(n, _state["scale"])


def register_assets(assets):
    """{ad: {'dark': yol, 'light': yol}} — QSS içindeki %LEFT% %RIGHT% %DOWN% %CHECK% belirteçleri bunlarla doldurulur."""
    _state["assets"] = dict(assets or {})


def asset(name):
    """Geçerli temaya uygun görsel yolu (kayıtlı değilse None)."""
    a = _state["assets"].get(name)
    return a.get("light" if _state["pal"]["mode"] == "light" else "dark") if a else None


def themed(qss):
    out = tc.themed_qss(qss, _state["pal"])
    if "%" in out:
        for tok in ("LEFT", "RIGHT", "DOWN", "CHECK"):
            path = asset(tok.lower())
            if path: out = out.replace("%" + tok + "%", path)
    return out


def ss(widget, qss):
    """Stili (koyu tema için yazılmış) geçerli temaya çevirip uygular; özgün metni widget üzerinde saklar."""
    try: widget._qss_src = qss
    except Exception: pass
    widget.setStyleSheet(themed(qss))


def restyle(widget):
    """Widget'ın saklı özgün stilini geçerli temayla yeniden uygular (alt widget'lar için ayrıca çağrılır)."""
    src = getattr(widget, "_qss_src", None)
    if src is not None: widget.setStyleSheet(themed(src))


def mapped(spec, strict=False):
    """Tek renk (QColor metni) için tema karşılığı."""
    return tc.map_color(spec, _state["pal"], strict=strict)


def overlay(alpha):
    """Geçerli temanın saydam katman rengi (r, g, b, a)."""
    return tc.overlay_rgba(_state["pal"], alpha)



STYLE = "QLabel { color: #eef2f7; font-size: 11px; }"

MENU_STYLE = """
QMenu { background: #1d222b; color: #eef2f7; border: 1px solid rgba(255,255,255,45); padding: 6px; border-radius: 8px; }
QMenu::item { padding: 7px 22px 7px 14px; border-radius: 6px; }
QMenu::item:selected { background: rgba(255,255,255,38); }
QMenu::separator { height: 1px; background: rgba(255,255,255,35); margin: 5px 8px; }
"""

def bar_color(p):
    return "#ff5d62" if p >= 80 else "#ffb02e" if p >= 50 else "#34d399"
