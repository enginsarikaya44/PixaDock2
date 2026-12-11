"""Çerçevesiz pencereleri kenar ve köşelerden yeniden boyutlandırma (ResizeMixin)."""
from PyQt6.QtCore import (QEvent, QTimer, Qt)
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (QApplication, QWidget)


class ResizeMixin:
    """Çerçevesiz pencereyi dört kenardan ve dört köşeden yeniden boyutlandırma.
    Kenar boşluğundaki (RS_MARGIN px) fare imleci boyutlandırma imlecine döner; tutup sürükleyince boyut değişir."""
    RS_MARGIN = 7
    size_key = "start_size"

    def _rs_init(self):
        self._rs = None; self._ov_cursor = None
        self._rs_timer = QTimer(self); self._rs_timer.timeout.connect(self._rs_poll)

    def _edges(self, p):
        m = self.RS_MARGIN; w, h = self.width(), self.height()
        return (p.x() <= m, p.x() >= w - m, p.y() <= m, p.y() >= h - m)   # sol, sağ, üst, alt

    def _rs_cursor(self, ed):
        l, r, t, b = ed
        if (l and t) or (r and b): return Qt.CursorShape.SizeFDiagCursor
        if (r and t) or (l and b): return Qt.CursorShape.SizeBDiagCursor
        if l or r: return Qt.CursorShape.SizeHorCursor
        if t or b: return Qt.CursorShape.SizeVerCursor
        return None

    def _rs_set_cursor(self, c):
        if c == self._ov_cursor: return
        if self._ov_cursor is not None: QApplication.restoreOverrideCursor()
        self._ov_cursor = c
        if c is not None: QApplication.setOverrideCursor(QCursor(c))

    def _rs_poll(self):
        if not self.isVisible() or self._rs is not None: return
        p = self.mapFromGlobal(QCursor.pos())
        c = None
        if self.rect().contains(p) and not QApplication.mouseButtons():
            c = self._rs_cursor(self._edges(p))
        self._rs_set_cursor(c)

    def _rs_apply(self, gp):
        (l, r, t, b), g0, p0 = self._rs
        dx, dy = gp.x() - p0.x(), gp.y() - p0.y()
        mn, mx = self.minimumSize(), self.maximumSize()
        w, h = g0.width(), g0.height()
        if r: w = g0.width() + dx
        if l: w = g0.width() - dx
        if b: h = g0.height() + dy
        if t: h = g0.height() - dy
        w = max(mn.width(), min(mx.width(), w)); h = max(mn.height(), min(mx.height(), h))
        x = g0.right() + 1 - w if l else g0.x()      # sol/üstten çekerken karşı kenar sabit kalır
        y = g0.bottom() + 1 - h if t else g0.y()
        self.setGeometry(x, y, w, h)

    def _rs_stop(self):
        self._rs = None; self._rs_set_cursor(None); self._rs_timer.stop()
        QApplication.instance().removeEventFilter(self)

    def showEvent(self, e):
        QApplication.instance().installEventFilter(self); self._rs_timer.start(40)
        super().showEvent(e)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Type.MouseButtonPress:
            if isinstance(obj, QWidget) and obj.window() is self and ev.button() == Qt.MouseButton.LeftButton:
                ed = self._edges(self.mapFromGlobal(QCursor.pos()))
                if any(ed):
                    self._rs = (ed, self.geometry(), QCursor.pos()); return True
        elif t == QEvent.Type.MouseMove:
            if self._rs is not None:
                self._rs_apply(QCursor.pos()); return True
        elif t == QEvent.Type.MouseButtonRelease:
            if self._rs is not None:
                self._rs = None
                self.bar.cfg[self.size_key] = [self.width(), self.height()]; self.bar.save_cfg()
                return True
        return super().eventFilter(obj, ev)
