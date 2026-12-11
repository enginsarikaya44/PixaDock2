"""Ortak yardımcılar: hata günlüğü (crash) ve güvenli çağrı dekoratörü (_safe)."""
import os
import sys
from .config import DATA_DIR


def _safe(fn):
    """Yavaş/riskli işlemlerde Python hatası uygulamayı düşürmesin; error.log'a yazılsın."""
    def wrapper(*a, **k):
        try: return fn(*a, **k)
        except Exception: crash(*sys.exc_info())
    wrapper.__name__ = getattr(fn, "__name__", "wrapper")
    return wrapper

def crash(exc_type, exc, tb):
    import traceback
    text = "".join(traceback.format_exception(exc_type, exc, tb)); print(text)
    try:
        with open(os.path.join(DATA_DIR, "error.log"), "a", encoding="utf-8") as f: f.write(text + "\n")
    except Exception: pass
