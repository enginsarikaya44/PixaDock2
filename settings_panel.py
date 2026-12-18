"""Çubuk ayarları paneli (simgeleri aç/kapat)."""
from PyQt6.QtCore import (QEvent, QRectF, Qt)
from PyQt6.QtGui import (QBrush, QColor, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import (QApplication, QCheckBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)
from .theme import ss
from .themefx import (ThemeFx, paint_panel)
from .i18n import tr


# ----------------------------- ÇUBUK AYARLARI (simgeleri aç/kapat) -----------------------------
SETTINGS_STYLE = """
QLabel { color: #eef2f7; }
QCheckBox { color: #eef2f7; font-size: 12px; spacing: 8px; padding: 3px 2px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid rgba(255,255,255,90); background: rgba(255,255,255,18); }
QCheckBox::indicator:checked { background: #2f86e0; border: 1px solid #2f86e0; image: url(%CHECK%); }
QPushButton { background: rgba(255,255,255,26); border: none; border-radius: 10px; padding: 7px 16px; color: #ffffff; font-size: 12px; }
QPushButton:hover { background: rgba(255,255,255,48); }
"""

WIDGET_TOGGLES = [("w:meters", tr("Kullanım sayaçları")), ("w:nowplaying", tr("Çalan medya")), ("w:battery", tr("Pil durumu")),
                  ("w:weather", tr("Hava durumu")), ("w:clock", tr("Saat / takvim")), ("w:sysmon", tr("Sistem göstergesi (CPU / RAM)"))]

# (ayar anahtarı, etiket, açıklama) — Shell.option / set_option ile okunur ve yazılır
BEHAVIOR_TOGGLES = [
    ("anim", tr("Simge animasyonları"), tr("Üzerine gelince büyüme, tıklayınca zıplama")),
    ("fs_hide", tr("Tam ekranda çubuğu gizle"), tr("Oyun, video ya da sunum tam ekrandayken o ekrandaki çubuk gizlenir")),
    ("game_mode", tr("Oyun modu"), tr("Tam ekranda arka plan yoklamalarını (medya, gamepad, sistem göstergesi) duraklatır")),
]

class SettingsPanel(ThemeFx, QWidget):
    def __init__(self, bar):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.NoDropShadowWindowHint)
        self.bar = bar; self.body = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(520)
        ss(self, SETTINGS_STYLE)
        self.root = QVBoxLayout(self); self.root.setContentsMargins(22, 18, 22, 16); self.root.setSpacing(10)

    def _group(self, title, items, ncols=1):
        box = QVBoxLayout(); box.setSpacing(2)
        t = QLabel(title); ss(t, "font-size:10px; font-weight:700; color:#7cc2ff; margin-bottom:2px;")
        box.addWidget(t)
        grid = QGridLayout(); grid.setHorizontalSpacing(18); grid.setVerticalSpacing(0)
        hidden = set(self.bar.cfg.get("hidden", []))
        for i, (iid, label) in enumerate(items):
            cb = QCheckBox(label); cb.setChecked(iid not in hidden)
            cb.toggled.connect(lambda on, k=iid: self.bar.set_item_visible(k, on))
            grid.addWidget(cb, i // ncols, i % ncols)
        box.addLayout(grid); box.addStretch(1)
        return box

    def refresh(self):
        if self.body is not None:
            self.body.setParent(None); self.body.deleteLater()
        self.body = QWidget(); bl = QVBoxLayout(self.body); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(12)
        head = QLabel(tr("Çubuk ayarları")); ss(head, "font-size:15px; font-weight:800; color:#ffffff;")
        sub = QLabel(tr("Çubukta görünecek simgeleri aç / kapat")); ss(sub, "font-size:11px; color:#aab6c4;")
        bl.addWidget(head); bl.addWidget(sub)
        cols = QHBoxLayout(); cols.setSpacing(24)
        apps = [(d[0], d[2].split("\n")[0]) for d in self.bar.app_defs() if d[0].startswith("app:")]
        ctrl = [(d[0], d[2].split("\n")[0]) for d in self.bar.ctrl_defs()]
        cols.addLayout(self._group(tr("UYGULAMA SİMGELERİ"), apps)); cols.addLayout(self._group(tr("KONTROL SİMGELERİ"), ctrl))
        bl.addLayout(cols)
        bl.addLayout(self._group(tr("BİLGİ ALANLARI"), WIDGET_TOGGLES, ncols=2))
        bl.addLayout(self._behavior())
        bl.addStretch(1)
        foot = QHBoxLayout(); foot.addStretch(1)
        b_all = QPushButton(tr("Hepsini göster")); b_all.clicked.connect(lambda _=False: self.show_all())
        b_close = QPushButton(tr("Kapat")); b_close.clicked.connect(lambda _=False: self.close())
        foot.addWidget(b_all); foot.addWidget(b_close); bl.addLayout(foot)
        self.root.addWidget(self.body)

    def _behavior(self):
        box = QVBoxLayout(); box.setSpacing(2)
        t = QLabel(tr("DAVRANIŞ")); ss(t, "font-size:10px; font-weight:700; color:#7cc2ff; margin-bottom:2px;"); box.addWidget(t)
        for key, label, hint in BEHAVIOR_TOGGLES:
            cb = QCheckBox(label); cb.setChecked(self.bar.option(key)); cb.setToolTip(hint)
            cb.toggled.connect(lambda on, k=key: self.bar.set_option(k, on))
            h = QLabel(hint); h.setWordWrap(True); ss(h, "font-size:10px; color:#8fa0b5; margin-left:26px; margin-bottom:2px;")
            box.addWidget(cb); box.addWidget(h)
        return box

    def show_all(self):
        self.bar.cfg["hidden"] = [h for h in self.bar.cfg.get("hidden", []) if h.startswith("custom:")]
        self.bar.save_cfg(); self.bar.rebuild(); self.bar.apply_visibility(); self.refresh()

    def open_at(self, bar_rect):
        g = self.bar.screen_geo(bar_rect)
        self.refresh(); self.adjustSize(); w, h = self.width(), self.height()
        x = max(g.left() + 8, min(bar_rect.center().x() - w // 2, g.right() - w - 8))
        y = bar_rect.top() - h - 10 if bar_rect.center().y() > g.center().y() else bar_rect.bottom() + 10
        y = max(g.top() + 8, min(y, g.bottom() - h - 8))
        self.move(x, y); self.show(); self.raise_(); self.activateWindow()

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
