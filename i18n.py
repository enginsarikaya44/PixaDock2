"""Arayüz dili (Qt'siz). Metinler kodda Türkçe yazılır; `tr("…")` seçili dil İngilizceyse karşılığını döner.

Dil, ayar dosyasından modül yüklenirken okunur (modül düzeyindeki sabitler de çevrilsin diye); dil değişikliği
programı yeniden başlatınca uygulanır. Sözlükte karşılığı olmayan metin Türkçe kalır (eksik çeviri programı bozmaz).
"""
import json

from .paths import CONFIG_FILE

LANGUAGES = (("tr", "Türkçe"), ("en", "English"))
DEFAULT_LANGUAGE = "tr"


def _valid(code):
    return code if code in dict(LANGUAGES) else DEFAULT_LANGUAGE


def _load():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return _valid(d.get("language")) if isinstance(d, dict) else DEFAULT_LANGUAGE
    except Exception:
        return DEFAULT_LANGUAGE


_state = {"lang": _load(), "table": None}


def lang():
    return _state["lang"]


def set_language(code):
    """Geçerli dili değiştirir (ayar dosyasına yazmaz). Zaten oluşturulmuş arayüz metinleri yeniden başlatınca güncellenir."""
    _state["lang"] = _valid(code); _state["table"] = None
    return _state["lang"]


def _table():
    if _state["table"] is None:
        if _state["lang"] == "en":
            from .i18n_en import EN
            _state["table"] = EN
        else:
            _state["table"] = {}
    return _state["table"]


def tr(text):
    """Türkçe metnin seçili dildeki karşılığı. Aynı Türkçe kelimenin farklı anlamları "metin||bağlam" biçiminde
    ayrılır (ör. "Kapat||güç" = Shut down, "Kapat" = Close); Türkçede bağlam etiketi gösterilmez."""
    out = _table().get(text)
    if out is not None: return out
    return text.split("||", 1)[0]


def pct(value):
    """Yüzde yazımı: Türkçede "%45", İngilizcede "45%"."""
    return f"{value}%" if _state["lang"] == "en" else f"%{value}"
