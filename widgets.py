"""Ortak arayüz parçaları: IconButton, ayraç, menü eylemi, kullanım sayaçları, pil göstergesi."""
from PyQt6.QtCore import (QPointF, QRectF, QSize, Qt)
from PyQt6.QtGui import (QAction, QColor, QFont, QPainter, QPen, QPolygonF)
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget)
from .icons import (P, draw_icon)
from .power import (_XI_BATT_COLORS, battery_info)
from .theme import (bar_color, pal, px, scale_pct, ss)
from .themefx import (ov_color, qcolor)
from .i18n import tr


class IconButton(QPushButton):
    """Tıklanabilir ikon. reorder=True ise basılı tutup sürükleyerek sırası değiştirilebilir."""
    def __init__(self, kind, tip="", size=38, icon=24, letter=None, qicon=None, scalable=False):
        super().__init__()
        if scalable: size, icon = px(size), px(icon)          # çubuk simgeleri geçerli ölçeğe göre boyutlanır
        self._rad = px(11) if scalable else 11
        self.kind, self.isize, self.letter, self.qicon = kind, icon, letter, qicon
        self.hover = self.dragging = False
        self.reorder = False
        self.item_id = self.strip = self.strip_name = self.custom = None
        self._press = None
        self.gamepad_pads = []   # [(user_index, battery_level)] — yalnızca bt butonunda kullanılır
        self.setFixedSize(size, size); self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor); self.setFlat(True)

    def set_scaled(self, size, icon):
        """Ölçek değişince boyutu yeniden hesaplar (çubuk simgeleri için)."""
        self.isize = px(icon); self._rad = px(11); self.setFixedSize(px(size), px(size)); self.update()

    def enterEvent(self, e): self.hover = True; self.update()
    def leaveEvent(self, e): self.hover = False; self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = e.globalPosition().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.reorder and self._press is not None and (e.buttons() & Qt.MouseButton.LeftButton):
            gp = e.globalPosition().toPoint()
            if not self.dragging and (gp - self._press).manhattanLength() > 8 and not self.window().cfg.get("locked"):
                self.dragging = True; self.setDown(False)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self.dragging:
                self.window().reorder(self, gp.x()); self.update(); return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._press = None
        if self.dragging:
            self.dragging = False; self.setDown(False)
            self.setCursor(Qt.CursorShape.PointingHandCursor); self.update()
            self.window().order_changed(self); return
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        if self.reorder: self.window().item_menu(self, e.globalPos()); e.accept()
        else: e.ignore()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.dragging:
            p.setBrush(ov_color(70)); p.setPen(QPen(QColor(*pal()["focus"], 220), 1.5))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), self._rad, self._rad)
        elif self.hover or self.isDown():
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(ov_color(55 if self.isDown() else 34))
            p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), self._rad, self._rad)
        s = self.isize * (0.92 if self.isDown() else 1.0)
        x0, y0 = (self.width() - s) / 2, (self.height() - s) / 2
        if self.qicon and not self.qicon.isNull():
            pm = self.qicon.pixmap(QSize(int(s), int(s)))
            p.drawPixmap(int(x0), int(y0), pm)
        else:
            draw_icon(p, self.kind, QRectF(x0, y0, s, s))
        if self.letter and (not self.qicon or self.qicon.isNull()):
            f = QFont("Segoe UI"); f.setBold(True); f.setPixelSize(max(8, int(s * 0.38))); p.setFont(f)
            p.setPen(QColor("#0b2342"))
            p.drawText(QRectF(x0, y0 + s * 7 / 24, s, s * 14 / 24), Qt.AlignmentFlag.AlignCenter, self.letter)
        if self.gamepad_pads:
            self._draw_gamepad_badge(p)

    def _draw_gamepad_badge(self, p):
        """Bluetooth ikonunun sağ altına mini gamepad + pil rozeti çizer."""
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pads = self.gamepad_pads
        n = len(pads)
        level, pct = pads[0][1], pads[0][2]   # ilk gamepad: seviye (0-3 / None) ve yüzde (None = bilinmiyor)

        col = QColor(_XI_BATT_COLORS[level] if level is not None else "#7b8794")
        W, H = float(self.width()), float(self.height())
        bw, bh = 21.0, 13.0
        bx, by = W - bw - 1.0, H - bh - 1.0

        # --- karanlık zemin ---
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(10, 14, 22, 220))
        p.drawRoundedRect(QRectF(bx - 1, by - 1, bw + 2, bh + 2), 4, 4)

        # --- mini gamepad gövdesi (iki tutma yeri + orta gövde) ---
        p.setBrush(col)
        # sol tutma
        p.drawRoundedRect(QRectF(bx + 0.5, by + 0.5, 6, 7), 2.5, 2.5)
        # sağ tutma
        p.drawRoundedRect(QRectF(bx + bw - 6.5, by + 0.5, 6, 7), 2.5, 2.5)
        # orta gövde (biraz daha ince, ortada)
        p.drawRoundedRect(QRectF(bx + 4, by + 2.5, bw - 8, bh - 4.5), 2, 2)

        # --- pil seviyesi göstergesi (4 nokta, iç kısımda) ---
        p.setPen(Qt.PenStyle.NoPen)
        dot_r = 1.1
        spacing = 3.4
        total_w = 3 * spacing
        dx0 = bx + bw / 2 - total_w / 2
        dy0 = by + bh - 3.8
        if pct is None:
            for i in range(4):
                lit = (level is not None and i <= level)
                dot_col = QColor(255, 255, 255, 230 if lit else 55)
                p.setBrush(dot_col)
                p.drawEllipse(QPointF(dx0 + i * spacing, dy0), dot_r, dot_r)
        else:
            f = QFont("Segoe UI"); f.setBold(True); f.setPixelSize(7); p.setFont(f)
            p.setPen(QColor("#07121a"))
            p.drawText(QRectF(bx + 3, by + 1.5, bw - 6, bh - 3), Qt.AlignmentFlag.AlignCenter, str(pct))

        # --- birden fazla gamepad varsa sayı rozeti ---
        if n > 1:
            p.setBrush(QColor("#4da3ff"))
            p.drawEllipse(QRectF(bx - 2, by - 5, 9, 9))
            f = QFont("Segoe UI"); f.setBold(True); f.setPixelSize(6); p.setFont(f)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRectF(bx - 2, by - 5, 9, 9), Qt.AlignmentFlag.AlignCenter, str(n))

        p.restore()

def sep(scalable=False):
    s = QWidget(); s.setFixedSize(1, px(28) if scalable else 28); ss(s, "background: rgba(255,255,255,45);")
    return s

def act(menu, text, fn, checkable=False, checked=False):
    a = QAction(text, menu)
    if checkable:
        a.setCheckable(True); a.setChecked(checked); a.triggered.connect(lambda v=False: fn(v))
    else:
        a.triggered.connect(lambda _=False: fn())
    menu.addAction(a); return a

# ------------------------ KULLANIM SAYAÇLARI ------------------------
class UsageMeter(QWidget):
    def __init__(self, name, rows):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(px(4), 0, px(4), 0); lay.setSpacing(px(2))
        title = QLabel(name); ss(title, f"font-size:{px(11)}px; font-weight:700; color:#ffffff;")
        lay.addWidget(title)
        for label, pct, text in rows:
            r = QHBoxLayout(); r.setSpacing(px(6))
            l = QLabel(label); l.setFixedWidth(px(18)); ss(l, f"font-size:{px(10)}px; color:#aab6c4;")
            b = QProgressBar(); b.setRange(0, 100); b.setValue(int(pct)); b.setTextVisible(False); b.setFixedSize(px(54), max(3, px(4)))
            rad = max(1, px(2))
            ss(b, f"QProgressBar{{background:rgba(255,255,255,40);border:none;border-radius:{rad}px;}}"
                  f"QProgressBar::chunk{{background:{bar_color(pct)};border-radius:{rad}px;}}")
            t = QLabel(text); ss(t, f"font-size:{px(10)}px; color:#aab6c4;")
            r.addWidget(l); r.addWidget(b); r.addWidget(t); lay.addLayout(r)

class BatteryWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.info = None; self.setFixedSize(px(76), px(30)); self.setVisible(False)

    def apply_scale(self):
        self.setFixedSize(px(76), px(30)); self.update()

    def refresh(self):
        self.info = battery_info()
        self.setVisible(self.info is not None and not getattr(self, "user_hidden", False))
        if self.info:
            pct, ac, secs = self.info
            tip = tr("Pil %{0} • ").format(pct) + (tr("Şarj oluyor") if ac else tr("Pilde"))
            if not ac and secs != 0xFFFFFFFF: tip += tr(" • {0} sa {1} dk kaldı").format(secs // 3600, (secs % 3600) // 60)
            self.setToolTip(tip)
        self.update()

    def paintEvent(self, _):
        if not self.info: return
        pct, ac, _s = self.info
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = scale_pct() / 100.0; p.scale(k, k)                      # çizim 76x30'luk tasarım koordinatlarında
        col = QColor("#34d399") if (ac or pct > 30) else QColor("#ffb02e") if pct > 15 else QColor("#ff5d62")
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(ov_color(210), 1.5))
        p.drawRoundedRect(QRectF(1, 8, 25, 14), 3.5, 3.5)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(ov_color(210)); p.drawRoundedRect(QRectF(27, 12, 2.5, 6), 1, 1)
        p.setBrush(col); p.drawRoundedRect(QRectF(3.2, 10.2, max(2.0, 20.6 * pct / 100), 9.6), 2, 2)
        if ac:
            p.setBrush(QColor("#0b1a12"))
            p.drawPolygon(QPolygonF([P(14.5, 9.5), P(10.5, 15.5), P(13.2, 15.5), P(12.2, 20.5), P(16.8, 14), P(14, 14)]))
        f = QFont("Segoe UI"); f.setBold(True); f.setPixelSize(12); p.setFont(f); p.setPen(qcolor("#ffffff"))
        p.drawText(QRectF(34, 0, 42, 30), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, f"{pct}%")
