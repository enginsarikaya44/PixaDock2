"""Qt için ortak yardımcılar: gölgesiz/şeffaf menüler (QMenu alt sınıfı)."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMenu as _QMenu


def _soften(m):
    """Menülerde dikdörtgen gölge/kare iz kalmasın: gölgesiz + şeffaf zemin (yuvarlak köşeler temiz görünür)."""
    m.setWindowFlags(m.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    m.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

class QMenu(_QMenu):
    def __init__(self, *a, **k):
        super().__init__(*a, **k); _soften(self)
    def addMenu(self, *a):
        r = super().addMenu(*a)
        if isinstance(r, _QMenu): _soften(r)
        return r
