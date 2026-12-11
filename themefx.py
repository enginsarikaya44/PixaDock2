"""Tema boyama ve pencere efektleri (Qt): ortak panel zemini, bulanıklık, yuvarlak maske, stilleri yeniden uygulama."""
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRegion
from PyQt6.QtWidgets import QWidget

from . import blur
from .theme import mapped, overlay, pal, restyle


def qcolor(spec, strict=False):
    """Koyu tema için yazılmış bir renk metninin geçerli temadaki QColor karşılığı."""
    return QColor(mapped(spec, strict))


def ov_color(alpha):
    """Geçerli temanın saydam katmanı (koyuda beyaz, açıkta siyah)."""
    r, g, b, a = overlay(alpha)
    return QColor(r, g, b, a)


def panel_alpha(popup=True):
    """Panel zemininin opaklığı. Bulanıklık açıkken efekt görünsün diye biraz azaltılır; ama metin her zaman okunur kalsın diye
    bir taban uygulanır (efekt Windows'ta çalışmazsa arkadaki masaüstü görünür, açık temada koyu yazı okunmaz hâle geliyordu).
    popup=True: yoğun metinli pencereler (takvim, Başlat, paneller) daha yüksek taban kullanır."""
    p = pal(); a = p["alpha"]
    if p["blur"] != "none": a = int(a * 0.8)
    light = p["mode"] == "light"
    floor = (215 if light else 180) if popup else (170 if light else 110)
    return max(a, floor)


def paint_panel(widget, radius=18, flat=None, popup=True):
    """Yuvarlak köşeli gradyan panel zemini + kenarlık. flat='top'|'bottom': o kenardaki köşeler düz (ekrana yapışık çubuk).
    Çizimi sürdürmek isteyenler için QPainter döner."""
    t = pal(); a = panel_alpha(popup)
    p = QPainter(widget); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    p.fillRect(widget.rect(), Qt.GlobalColor.transparent)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    g = QLinearGradient(0, 0, 0, widget.height())
    g.setColorAt(0, QColor(*t["bg_top"], a)); g.setColorAt(1, QColor(*t["bg_bottom"], a))
    r = QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
    ext = radius + 6
    if flat == "bottom": r = r.adjusted(0, 0, 0, ext)
    elif flat == "top": r = r.adjusted(0, -ext, 0, 0)
    p.setBrush(QBrush(g)); p.setPen(QPen(QColor(*t["border"]), 1))
    p.drawRoundedRect(r, radius, radius)
    return p


def rounded_region(w, h, radius, flat=None):
    """Pencere maskesi: köşeler yuvarlak (bulanıklık yalnızca bu bölgede görünsün, kare iz kalmasın).
    Yarıçap çizilen panelinkinden biraz küçük tutulur: panelin yumuşatılmış kenarı maskenin içinde kalır, testere dişi olmaz."""
    radius = max(0.0, radius - 1.5)
    ext = radius + 6
    path = QPainterPath()
    r = QRectF(0, 0, w, h)
    if flat == "bottom": r = r.adjusted(0, 0, 0, ext)
    elif flat == "top": r = r.adjusted(0, -ext, 0, 0)
    path.addRoundedRect(r, radius, radius)
    return QRegion(path.toFillPolygon().toPolygon()).intersected(QRegion(0, 0, w, h))


def _wants_mask(widget):
    """Efekt açıksa ya da bu pencerede daha önce kullanıldıysa yuvarlak maske tutulur (efekt kapatıldıktan sonra da)."""
    return pal()["blur"] != "none" or getattr(widget, "_fx_used", False)


def apply_fx(widget, radius=18, flat=None):
    """Görünür bir pencereye geçerli bulanıklık/Mica ayarını, çerçeve düzeltmesini ve yuvarlak maskeyi uygular."""
    t = pal()
    try: hwnd = int(widget.winId())
    except Exception: return "none"
    if t["blur"] == "none":
        if getattr(widget, "_fx_on", False):             # Windows'a yalnızca daha önce efekt uygulandıysa "kaldır" de
            blur.clear(hwnd); widget._fx_on = False
        else:
            blur.reset_frame(hwnd)                          # Windows 11'in kendi köşe/kenarlığı hiçbir modda görünmesin
        eff = "none"
    else:
        eff = blur.apply(hwnd, t["blur"], tint_rgb=t["bg_bottom"], opacity=t["opacity"], dark=(t["mode"] == "dark"))
        widget._fx_on = eff != "none"
        if widget._fx_on: widget._fx_used = True
    if _wants_mask(widget): widget.setMask(rounded_region(widget.width(), widget.height(), radius, flat))
    else: widget.clearMask()
    return eff


class ThemeFx:
    """Üst düzey panel/çubuk pencereleri için karışım sınıfı (QWidget'tan ÖNCE yazılmalı):
    gösterilirken ve yeniden boyutlanırken bulanıklık efektini/maskeyi günceller."""
    fx_radius = 18

    def fx_flat(self):
        return None

    def fx_refresh(self):
        if self.isVisible(): apply_fx(self, self.fx_radius, self.fx_flat())

    def showEvent(self, e):
        super().showEvent(e); self.fx_refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.isVisible() and _wants_mask(self): self.setMask(rounded_region(self.width(), self.height(), self.fx_radius, self.fx_flat()))


def retheme_tree(root):
    """Pencere ve tüm alt widget'larının saklı stillerini geçerli temayla yeniden uygular ve yeniden çizdirir."""
    restyle(root)
    for w in root.findChildren(QWidget):
        restyle(w); w.update()
    root.update()
    if hasattr(root, "fx_refresh"): root.fx_refresh()
