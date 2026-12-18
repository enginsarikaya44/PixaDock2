"""Çubuğa bağlı açılır paneller için ortak taban: konumlama, odak kaybında kapanma, Esc, tema zemini."""
import time

from PyQt6.QtCore import QEvent, QRect, Qt
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QWidget

from .theme import ss
from .themefx import ThemeFx, paint_panel

PANEL_STYLE = """
QLabel { color: #eef2f7; }
QPushButton#seg { background: rgba(255,255,255,24); border: none; border-radius: 9px; padding: 7px 12px; color: #ffffff; font-size: 12px; }
QPushButton#seg:hover { background: rgba(255,255,255,40); }
QPushButton#seg:checked { background: #2f86e0; color: #fffffe; }
QPushButton#act { background: rgba(255,255,255,26); border: none; border-radius: 10px; padding: 8px 14px; color: #ffffff; font-size: 12px; }
QPushButton#act:hover { background: rgba(255,255,255,48); }
QPushButton#act:disabled { color: #8fa0b5; }
QPushButton#primary { background: #2f86e0; border: none; border-radius: 10px; padding: 8px 18px; color: #fffffe; font-size: 13px; font-weight: 700; }
QPushButton#primary:hover { background: #4da3ff; }
QPushButton#link { background: transparent; border: none; color: #7cc2ff; font-size: 11px; padding: 4px 6px; }
QPushButton#link:hover { color: #ffffff; }
QLineEdit { background: rgba(255,255,255,24); border: 1px solid rgba(255,255,255,45); border-radius: 10px; padding: 6px 10px;
            color: #ffffff; font-size: 12px; selection-background-color: #2f86e0; }
QLineEdit:focus { border: 1px solid #4da3ff; }
QSpinBox { background: rgba(255,255,255,24); border: 1px solid rgba(255,255,255,45); border-radius: 8px; padding: 4px 6px;
           color: #ffffff; font-size: 12px; }
QSpinBox::up-button, QSpinBox::down-button { width: 0px; border: none; }
QCheckBox { color: #eef2f7; font-size: 12px; spacing: 8px; padding: 3px 2px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid rgba(255,255,255,90); background: rgba(255,255,255,18); }
QCheckBox::indicator:checked { background: #2f86e0; border: 1px solid #2f86e0; image: url(%CHECK%); }
QProgressBar { background: rgba(255,255,255,40); border: none; border-radius: 2px; }
QProgressBar::chunk { background: #4da3ff; border-radius: 2px; }
"""


def button(text, name="act", fn=None, checkable=False):
    b = QPushButton(text); b.setObjectName(name); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setCheckable(checkable)
    if fn is not None: b.clicked.connect(lambda _=False: fn())
    return b


def title_label(text):
    t = QLabel(text); ss(t, "font-size:15px; font-weight:800; color:#ffffff;")
    return t


def section_label(text):
    t = QLabel(text); ss(t, "font-size:10px; font-weight:700; color:#7cc2ff;")
    return t


class AnchoredPanel(ThemeFx, QWidget):
    """Çubuğun üstünde/altında açılan, odağı kaybedince kapanan panel. Alt sınıflar içeriği kurar."""

    def __init__(self, shell, width):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.bar = shell; self._anchor = None; self.last_hidden = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(width)
        ss(self, PANEL_STYLE)

    def toggle_at(self, bar_rect):
        if self.isVisible(): self.close(); return
        if time.time() - self.last_hidden < 0.3: return                # aynı tıklamayla kapanıp açılmasın
        self.open_at(bar_rect)

    def open_at(self, bar_rect, activate=True):
        self._anchor = QRect(bar_rect); self.before_open(); self.place()
        if not activate: self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.show(); self.raise_()
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        if activate: self.activateWindow(); self.after_open()

    def before_open(self): pass
    def after_open(self): pass

    def place(self):
        if self._anchor is None: return
        self.adjustSize()
        a = self._anchor; g = self.bar.screen_geo(a); w, h = self.width(), self.height()
        x = max(g.left() + 8, min(a.center().x() - w // 2, g.right() - w - 8))
        y = a.top() - h - 10 if a.center().y() > g.center().y() else a.bottom() + 10
        self.move(x, max(g.top() + 8, min(y, g.bottom() - h - 8)))

    def hideEvent(self, e):
        self.last_hidden = time.time(); super().hideEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow() and not self.bar._busy \
                and QApplication.activePopupWidget() is None:
            self.close()
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self.close()
        else: super().keyPressEvent(e)

    def paintEvent(self, _):
        paint_panel(self, 18)
