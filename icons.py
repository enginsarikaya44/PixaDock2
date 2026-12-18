"""Vektör ikon çizimi, harfli ikonlar ve ikon seçimi."""
import math
import os
import shutil
import tempfile
from PyQt6.QtCore import (QFileInfo, QPointF, QRectF, Qt)
from PyQt6.QtGui import (QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF)
from .icons_win import (appsfolder_icon, get_file_icon, icon_from_location)
from .theme import mapped, pal


# --------------------------- İKONLAR ---------------------------
def P(x, y): return QPointF(x, y)

def draw_icon(p, kind, r, tint=None):
    """24x24'lük bir koordinat sisteminde vektör ikon çizer."""
    p.save()
    p.translate(r.x(), r.y()); p.scale(r.width() / 24, r.height() / 24)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    nopen = Qt.PenStyle.NoPen

    def C(c):                  # tint: karo üzerindeki açık/koyu glif rengi; yoksa yalnızca serbest glif rengi temaya uyar
        return tint if (tint and c in ("#ffffff", "#f4f7fb")) else mapped(c, strict=True)
    def fill(c): p.setPen(nopen); p.setBrush(QColor(C(c)))
    def stroke(c, w=1.6):
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(C(c)), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    def grad(c1, c2, y0=0, y1=24):
        g = QLinearGradient(0, y0, 0, y1); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2))
        p.setPen(nopen); p.setBrush(QBrush(g))
    def tile(c1, c2): grad(c1, c2); p.drawRoundedRect(QRectF(1.5, 1.5, 21, 21), 5.5, 5.5)
    def speaker():
        fill("#f4f7fb"); p.drawPolygon(QPolygonF([P(2, 9), P(6, 9), P(11, 4.5), P(11, 19.5), P(6, 15), P(2, 15)]))

    if kind == "win":
        grad("#4cc2ff", "#0a74e8")
        for x, y in ((2, 2), (13, 2), (2, 13), (13, 13)):
            p.drawRoundedRect(QRectF(x, y, 9, 9), 1.6, 1.6)

    elif kind == "browser":
        grad("#5ac8ff", "#1565e8"); p.drawEllipse(QRectF(1.5, 1.5, 21, 21))
        stroke("#ffffff", 1.4); p.drawEllipse(QRectF(4.5, 4.5, 15, 15))
        fill("#ff5d62"); p.drawPolygon(QPolygonF([P(17, 7), P(10.3, 10.3), P(13.7, 13.7)]))
        fill("#ffffff"); p.drawPolygon(QPolygonF([P(7, 17), P(10.3, 10.3), P(13.7, 13.7)]))

    elif kind == "terminal":
        grad("#3a404a", "#1b1f26"); p.drawRoundedRect(QRectF(1.5, 3.5, 21, 17), 3.5, 3.5)
        stroke("#6b7684", 1.0); p.drawRoundedRect(QRectF(1.5, 3.5, 21, 17), 3.5, 3.5)
        stroke("#4ade80", 2.0); p.drawPolyline(QPolygonF([P(6.2, 9), P(10.2, 12), P(6.2, 15)]))
        stroke("#e8edf3", 2.0); p.drawLine(P(12.5, 16), P(17.5, 16))

    elif kind in ("folder", "folder_blue"):
        back, front = ((("#e8a317", "#c98a0a"), ("#ffe27a", "#f5b72b")) if kind == "folder"
                       else (("#2b7fd6", "#1b5fb0"), ("#7cc2ff", "#2f86e0")))
        grad(*back); p.drawRoundedRect(QRectF(1.5, 3.5, 10, 6), 2, 2)
        grad(*front); p.drawRoundedRect(QRectF(1.5, 7, 21, 14), 2.5, 2.5)

    elif kind == "file":
        path = QPainterPath(); path.moveTo(5, 2); path.lineTo(14, 2); path.lineTo(19, 7); path.lineTo(19, 22); path.lineTo(5, 22); path.closeSubpath()
        grad("#ffffff", "#c6d4e6"); p.drawPath(path)
        fill("#9db4cf"); p.drawPolygon(QPolygonF([P(14, 2), P(14, 7), P(19, 7)]))
        stroke("#5b7fa8", 1.4)
        p.drawLine(P(8, 12), P(16, 12)); p.drawLine(P(8, 15.5), P(16, 15.5)); p.drawLine(P(8, 19), P(13, 19))

    elif kind == "download":
        tile("#34e0a1", "#0f9d6b"); stroke("#ffffff", 2.2)
        p.drawLine(P(12, 5.5), P(12, 14.5)); p.drawPolyline(QPolygonF([P(7.8, 10.8), P(12, 15), P(16.2, 10.8)]))
        p.drawLine(P(7, 18.5), P(17, 18.5))

    elif kind == "bin":
        path = QPainterPath(); path.moveTo(5.5, 8); path.lineTo(18.5, 8); path.lineTo(17.2, 21); path.lineTo(6.8, 21); path.closeSubpath()
        lt = pal()["mode"] == "light"                     # açık zeminde beyazımsı kutu görünmüyordu
        grad(*(("#9fb3c8", "#6d86a1") if lt else ("#e9f3fc", "#a9c6e0"))); p.drawPath(path)
        stroke("#7f97b1" if lt else "#e9f3fc", 2.2); p.drawLine(P(3.8, 5.8), P(20.2, 5.8)); p.drawRoundedRect(QRectF(9, 2.5, 6, 3), 1, 1)
        stroke("#3b82c4", 1.5)
        for x in (9.5, 12, 14.5): p.drawLine(P(x, 11), P(x, 18))

    elif kind == "bluetooth":
        tile("#4da3ff", "#1d5fd8"); stroke("#ffffff", 1.9)
        p.drawPolyline(QPolygonF([P(8, 8), P(16, 16), P(12, 20), P(12, 4), P(16, 8), P(8, 16)]))

    elif kind == "wifi":
        tile("#2dd4bf", "#0f9488"); stroke("#ffffff", 1.9)
        for rad in (4.5, 8.5, 12.5):
            p.drawArc(QRectF(12 - rad, 17.5 - rad, 2 * rad, 2 * rad), 45 * 16, 90 * 16)
        fill("#ffffff"); p.drawEllipse(QRectF(10.6, 16.6, 2.8, 2.8))

    elif kind == "cast":
        tile("#a78bfa", "#6d4aff"); stroke("#ffffff", 1.7)
        p.drawRoundedRect(QRectF(5, 6.5, 14, 9.5), 1.8, 1.8)
        p.drawLine(P(9.5, 19), P(14.5, 19)); p.drawLine(P(12, 16), P(12, 19))
        p.drawArc(QRectF(3.8, 10.3, 6.4, 6.4), 0, 90 * 16); p.drawArc(QRectF(1.2, 7.7, 11.6, 11.6), 0, 90 * 16)
        fill("#ffffff"); p.drawEllipse(QRectF(6.1, 12.6, 1.8, 1.8))

    elif kind == "gear":
        tile("#7b8794", "#3f4856"); stroke("#ffffff", 2.0); p.drawEllipse(QRectF(8.2, 8.2, 7.6, 7.6))
        stroke("#ffffff", 3.0)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(P(12 + 6.4 * math.cos(a), 12 + 6.4 * math.sin(a)), P(12 + 8.3 * math.cos(a), 12 + 8.3 * math.sin(a)))

    elif kind == "power":
        stroke("#f4f7fb", 2.0); p.drawArc(QRectF(5, 5, 14, 14), 125 * 16, 290 * 16); p.drawLine(P(12, 3.5), P(12, 11.5))

    elif kind in ("pin", "pin_on"):
        poly = QPolygonF([P(8, 3), P(16, 3), P(15, 9.5), P(18.5, 13.5), P(5.5, 13.5), P(9, 9.5)])
        if kind == "pin_on": fill("#78beff"); p.drawPolygon(poly)
        stroke("#f4f7fb" if kind == "pin" else "#78beff", 1.7); p.drawPolygon(poly); p.drawLine(P(12, 13.5), P(12, 21))

    elif kind == "wifi_g":
        stroke("#ffffff", 2.0)
        for rad in (4.5, 8.5, 12.5):
            p.drawArc(QRectF(12 - rad, 19 - rad, 2 * rad, 2 * rad), 45 * 16, 90 * 16)
        fill("#ffffff"); p.drawEllipse(QRectF(10.5, 18, 3, 3))

    elif kind == "bt_g":
        stroke("#ffffff", 2.0)
        p.drawPolyline(QPolygonF([P(7, 8), P(17, 16), P(12, 20.5), P(12, 3.5), P(17, 8), P(7, 16)]))

    elif kind == "moon_g":
        path = QPainterPath(); path.addEllipse(QRectF(4, 3.5, 17, 17))
        cut = QPainterPath(); cut.addEllipse(QRectF(9.5, 1, 15, 15))
        fill("#f4f7fb"); p.drawPath(path.subtracted(cut))

    elif kind == "cast_g":
        stroke("#ffffff", 1.9)
        p.drawRoundedRect(QRectF(3, 5, 18, 12), 2, 2)
        p.drawLine(P(8.5, 20), P(15.5, 20)); p.drawLine(P(12, 17), P(12, 20))
        p.drawArc(QRectF(2.5, 9.5, 7, 7), 0, 90 * 16); p.drawArc(QRectF(0, 7, 12, 12), 0, 90 * 16)
        fill("#ffffff"); p.drawEllipse(QRectF(5.1, 13.1, 1.8, 1.8))

    elif kind == "volmute":
        speaker(); stroke("#ff8a8f", 2.0)
        p.drawLine(P(14.5, 9), P(21, 15)); p.drawLine(P(21, 9), P(14.5, 15))

    elif kind == "sliders":
        tile("#7a86ff", "#3b4bd8"); stroke("#ffffff", 1.8)
        rows = ((7.5, 8.5), (12, 15.5), (16.5, 10.5))
        for y, kx in rows: p.drawLine(P(5.5, y), P(18.5, y))
        fill("#ffffff")
        for y, kx in rows: p.drawEllipse(QRectF(kx - 2.2, y - 2.2, 4.4, 4.4))

    elif kind == "sun":
        fill("#ffc933"); p.drawEllipse(QRectF(7, 7, 10, 10)); stroke("#ffc933", 1.8)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(P(12 + 7.5 * math.cos(a), 12 + 7.5 * math.sin(a)), P(12 + 10.2 * math.cos(a), 12 + 10.2 * math.sin(a)))

    elif kind in ("cloud", "rain"):
        y = 2 if kind == "rain" else 4
        grad(*(("#b8c6d6", "#7d93ab") if pal()["mode"] == "light" else ("#ffffff", "#b9c7d6")), 6, 20)
        p.drawEllipse(QRectF(2, 7 + y, 10, 10)); p.drawEllipse(QRectF(7, 3 + y, 11, 11))
        p.drawEllipse(QRectF(13, 7 + y, 9, 9)); p.drawRoundedRect(QRectF(6, 10 + y, 12, 7), 3, 3)
        if kind == "rain":
            stroke("#58b4ff", 1.8)
            for x in (8, 12.5, 17): p.drawLine(P(x, 20), P(x - 1.5, 23))

    elif kind == "vol":
        speaker(); stroke("#f4f7fb", 1.7)
        p.drawArc(QRectF(8, 8, 8, 8), -50 * 16, 100 * 16); p.drawArc(QRectF(5, 5, 14, 14), -50 * 16, 100 * 16)

    elif kind in ("voldn", "volup"):
        speaker(); stroke("#f4f7fb", 2.0); p.drawLine(P(14.5, 12), P(21, 12))
        if kind == "volup": p.drawLine(P(17.75, 8.75), P(17.75, 15.25))

    elif kind in ("prev", "next"):
        if kind == "next": p.translate(24, 0); p.scale(-1, 1)
        fill("#f4f7fb"); p.drawRoundedRect(QRectF(5, 6, 2.4, 12), 1, 1)
        p.drawPolygon(QPolygonF([P(19, 6), P(19, 18), P(9, 12)]))

    elif kind == "pause":
        fill("#f4f7fb"); p.setOpacity(0.18); p.drawEllipse(QRectF(1, 1, 22, 22)); p.setOpacity(1)
        fill("#f4f7fb"); p.drawRoundedRect(QRectF(8.2, 6.5, 3.2, 11), 1.1, 1.1); p.drawRoundedRect(QRectF(12.6, 6.5, 3.2, 11), 1.1, 1.1)

    elif kind == "play":
        fill("#f4f7fb"); p.setOpacity(0.18); p.drawEllipse(QRectF(1, 1, 22, 22)); p.setOpacity(1)
        fill("#f4f7fb"); p.drawPolygon(QPolygonF([P(9.5, 7), P(9.5, 17), P(17.5, 12)]))

    elif kind == "timer":                                   # kronometre: turuncu karo
        tile("#ffb648", "#f06a1d"); stroke("#ffffff", 1.9)
        p.drawEllipse(QRectF(5.5, 7, 13, 13)); p.drawLine(P(12, 13.5), P(12, 9.6)); p.drawLine(P(12, 13.5), P(14.8, 15.2))
        stroke("#ffffff", 2.2); p.drawLine(P(10, 4.3), P(14, 4.3)); p.drawLine(P(17.4, 7.4), P(18.6, 6.2))

    elif kind == "calc":                                    # hesap makinesi: gri-mavi karo, ekran + tuşlar
        tile("#8b9bb4", "#46546b"); fill("#ffffff"); p.drawRoundedRect(QRectF(6, 5, 12, 4.2), 1.2, 1.2)
        for i, (x, y) in enumerate(((6.2, 11.4), (10.6, 11.4), (15, 11.4), (6.2, 15.6), (10.6, 15.6), (15, 15.6))):
            if i == 5: fill("#ffb648")
            p.drawRoundedRect(QRectF(x, y, 2.9, 2.9), 0.8, 0.8)

    elif kind == "shot":                                    # ekran görüntüsü: pembe karo, kırpma köşeleri + makas izi
        tile("#ff7eb3", "#d63384"); stroke("#ffffff", 2.0)
        for (x, y), (dx, dy) in (((5.5, 5.5), (1, 1)), ((18.5, 5.5), (-1, 1)), ((5.5, 18.5), (1, -1)), ((18.5, 18.5), (-1, -1))):
            p.drawPolyline(QPolygonF([P(x, y + 4 * dy), P(x, y), P(x + 4 * dx, y)]))
        fill("#ffffff"); p.drawEllipse(QRectF(9.4, 9.4, 5.2, 5.2))

    elif kind == "pulse":                                   # sistem göstergesi başlığı: nabız çizgisi
        stroke("#4da3ff", 2.0); p.drawPolyline(QPolygonF([P(2, 13), P(7, 13), P(9.5, 6), P(13, 19), P(15.5, 11), P(17, 13), P(22, 13)]))

    elif kind == "back":
        stroke("#f4f7fb", 2.2)
        p.drawLine(P(19, 12), P(6, 12))
        p.drawPolyline(QPolygonF([P(11.5, 6.5), P(6, 12), P(11.5, 17.5)]))
    p.restore()

def kind_icon(kind, size=64):
    pm = QPixmap(size, size); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); draw_icon(p, kind, QRectF(0, 0, size, size)); p.end()
    return QIcon(pm)

TILE_COLORS = [("#ff8a5c", "#e5484d"), ("#4da3ff", "#1d5fd8"), ("#34e0a1", "#0f9d6b"),
               ("#a78bfa", "#6d4aff"), ("#ffc933", "#e08a00"), ("#2dd4bf", "#0f9488")]

def letter_icon(name, size=64):
    c1, c2 = TILE_COLORS[sum(map(ord, name)) % len(TILE_COLORS)]
    pm = QPixmap(size, size); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, 0, size); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(g)); p.drawRoundedRect(QRectF(3, 3, size - 6, size - 6), 15, 15)
    f = QFont("Segoe UI"); f.setBold(True); f.setPixelSize(int(size * 0.5)); p.setFont(f); p.setPen(QColor("#ffffff"))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, (name[:1] or "?").upper()); p.end()
    return QIcon(pm)

def icon_for(e, prov):
    if e.get("kind"): return kind_icon(e["kind"])
    if e.get("icon_loc"):                      # kısayolun özel ikonu (kısayol silinse de kalır)
        ic = icon_from_location(e["icon_loc"], e.get("icon_index", 0))
        if ic: return ic
    path = e.get("icon")
    if not path:
        l = e.get("launch", "")
        if l.lower().endswith(".exe"): path = shutil.which(l)
    if path:
        ic = get_file_icon(path)
        if ic and not ic.isNull(): return ic
        if os.path.exists(path) and not path.lower().endswith(".lnk"):
            ic = prov.icon(QFileInfo(path))
            if not ic.isNull(): return ic
    aumid = e.get("aumid")
    if not aumid and str(e.get("launch", "")).startswith("shell:AppsFolder\\"):
        aumid = e["launch"].split("\\", 1)[1]
    if aumid:
        ic = appsfolder_icon(aumid)
        if ic: return ic
    return letter_icon(e["name"])

def make_asset_pngs():
    """Stil dosyalarında url() ile kullanılan ok/onay işareti PNG'lerini üretir.
    Dönen: {ad: {'dark': koyu tema için (beyaz) görsel, 'light': açık tema için (koyu) görsel}}. 'check' her zaman beyazdır."""
    d = os.path.join(tempfile.gettempdir(), "pixadock_assets"); os.makedirs(d, exist_ok=True)
    shapes = {"left": [(40, 14), (20, 32), (40, 50)], "right": [(24, 14), (44, 32), (24, 50)],
              "down": [(14, 24), (32, 44), (50, 24)], "check": [(14, 34), (27, 46), (50, 18)]}
    out = {}
    for name, pts in shapes.items():
        out[name] = {}
        for variant, color in (("dark", "#ffffff"), ("light", "#ffffff" if name == "check" else "#2a3441")):
            pm = QPixmap(64, 64); pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(color), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in pts])); p.end()
            path = os.path.join(d, f"{name}-{variant}.png"); pm.save(path, "PNG"); out[name][variant] = path.replace("\\", "/")
    return out
