"""Görünüm paneli: tema (mod, vurgu rengi, saydamlık, arka plan efekti), ölçek, çoklu monitör ve ayar yedekleme."""
from PyQt6.QtCore import QEvent, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QHBoxLayout, QLabel,
                             QPushButton, QSlider, QVBoxLayout, QWidget)

from . import blur
from .theme import pal, ss
from .theme_core import (ACCENT_PRESETS, OPACITY_MAX, OPACITY_MIN, SCALE_MAX, SCALE_MIN, normalize_scale, normalize_theme)
from .themefx import ThemeFx, paint_panel
from .i18n import LANGUAGES, lang, pct as pct_text, tr

APPEARANCE_STYLE = """
QLabel { color: #eef2f7; }
QSlider::groove:horizontal { height: 6px; background: rgba(255,255,255,45); border-radius: 3px; }
QSlider::sub-page:horizontal { background: #4da3ff; border-radius: 3px; }
QSlider::handle:horizontal { background: #ffffff; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }
QComboBox { background: rgba(255,255,255,24); border: 1px solid rgba(255,255,255,45); border-radius: 10px;
            padding: 7px 12px; color: #ffffff; font-size: 12px; }
QComboBox:hover { background: rgba(255,255,255,36); }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url(%DOWN%); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: #1d222b; color: #eef2f7; border: 1px solid rgba(255,255,255,45);
            selection-background-color: rgba(255,255,255,45); outline: none; padding: 4px; }
QCheckBox { color: #eef2f7; font-size: 12px; spacing: 8px; padding: 3px 2px; }
QCheckBox:disabled { color: #8fa0b5; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid rgba(255,255,255,90); background: rgba(255,255,255,18); }
QCheckBox::indicator:checked { background: #2f86e0; border: 1px solid #2f86e0; image: url(%CHECK%); }
QPushButton#seg { background: rgba(255,255,255,24); border: none; border-radius: 9px; padding: 7px 14px; color: #ffffff; font-size: 12px; }
QPushButton#seg:hover { background: rgba(255,255,255,40); }
QPushButton#seg:checked { background: #2f86e0; color: #fffffe; }
QPushButton#act { background: rgba(255,255,255,26); border: none; border-radius: 10px; padding: 8px 14px; color: #ffffff; font-size: 12px; }
QPushButton#act:hover { background: rgba(255,255,255,48); }
QPushButton#act:disabled { color: #8fa0b5; }
"""


class Swatch(QPushButton):
    """Vurgu rengi örneği (daire); seçiliyse halka çizilir."""
    def __init__(self, color, tip):
        super().__init__()
        self.color = color; self.setCheckable(True); self.setFixedSize(28, 28)
        self.setToolTip(tip); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setFlat(True)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(self.color)); p.drawEllipse(QRectF(5, 5, 18, 18))
        if self.isChecked():
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor(pal()["fg_strong"]), 2)); p.drawEllipse(QRectF(2, 2, 24, 24))


def _title(text):
    t = QLabel(text); ss(t, "font-size:10px; font-weight:700; color:#7cc2ff; margin-top:4px;")
    return t


def _hint(text=""):
    t = QLabel(text); t.setWordWrap(True); ss(t, "font-size:10px; color:#8fa0b5;")
    return t


class AppearancePanel(ThemeFx, QWidget):
    BLUR_ITEMS = (("none", tr("Yok")), ("acrylic", tr("Akrilik (bulanık)")), ("mica", tr("Mica (Windows 11)")))

    def __init__(self, shell):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.bar = shell; self._anchor = None; self.last_hidden = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(460)
        ss(self, APPEARANCE_STYLE)
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 16); v.setSpacing(10)
        head = QLabel(tr("Görünüm ve ayarlar")); ss(head, "font-size:15px; font-weight:800; color:#ffffff;"); v.addWidget(head)

        # ---- TEMA ----
        v.addWidget(_title(tr("TEMA")))
        row = QHBoxLayout(); row.setSpacing(8); self.mode_group = QButtonGroup(self); self.mode_btns = {}
        for key, text in (("dark", tr("Koyu")), ("light", tr("Açık||tema")), ("auto", tr("Sistemle aynı"))):
            b = QPushButton(text); b.setObjectName("seg"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.mode_group.addButton(b); self.mode_btns[key] = b; row.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self._set(mode=k))
        row.addStretch(1); v.addLayout(row)

        arow = QHBoxLayout(); arow.setSpacing(4); self.swatches = []
        for name, hexc in ACCENT_PRESETS:
            sw = Swatch(hexc, name); self.swatches.append(sw); arow.addWidget(sw)
            sw.clicked.connect(lambda _=False, h=hexc: self._set(accent=h, accent_system=False))
        custom = QPushButton(tr("Özel…")); custom.setObjectName("act"); custom.setCursor(Qt.CursorShape.PointingHandCursor)
        custom.clicked.connect(lambda _=False: self._pick_custom()); arow.addStretch(1); arow.addWidget(custom); v.addLayout(arow)
        self.sys_accent = QCheckBox(tr("Windows vurgu rengini kullan"))
        self.sys_accent.toggled.connect(lambda on: self._set(accent_system=on)); v.addWidget(self.sys_accent)

        orow = QHBoxLayout(); orow.setSpacing(10); orow.addWidget(QLabel(tr("Saydamlık")))
        self.op_slider = QSlider(Qt.Orientation.Horizontal); self.op_slider.setRange(OPACITY_MIN, OPACITY_MAX)
        self.op_label = QLabel("93%"); self.op_label.setFixedWidth(40); self.op_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        orow.addWidget(self.op_slider, 1); orow.addWidget(self.op_label); v.addLayout(orow)
        self._op_timer = QTimer(self); self._op_timer.setSingleShot(True); self._op_timer.timeout.connect(lambda: self._set(opacity=self.op_slider.value()))
        self.op_slider.valueChanged.connect(lambda val: (self.op_label.setText(f"{val}%"), self._op_timer.start(120)))

        brow = QHBoxLayout(); brow.setSpacing(10); brow.addWidget(QLabel(tr("Arka plan efekti")))
        self.blur_combo = QComboBox()
        for key, text in self.BLUR_ITEMS: self.blur_combo.addItem(text, key)
        c = self.blur_combo.view().window(); c.setWindowFlags(c.windowFlags() | Qt.WindowType.NoDropShadowWindowHint)
        self.blur_combo.activated.connect(lambda i: self._set(blur=self.blur_combo.itemData(i)))
        brow.addWidget(self.blur_combo, 1); v.addLayout(brow)
        self.blur_hint = _hint(); v.addWidget(self.blur_hint)

        # ---- ÖLÇEK ----
        v.addWidget(_title(tr("ÖLÇEK (ÇUBUK VE İKONLAR)")))
        srow = QHBoxLayout(); srow.setSpacing(10)
        self.sc_slider = QSlider(Qt.Orientation.Horizontal); self.sc_slider.setRange(SCALE_MIN, SCALE_MAX)
        self.sc_slider.setSingleStep(5); self.sc_slider.setPageStep(10)
        self.sc_label = QLabel("100%"); self.sc_label.setFixedWidth(44); self.sc_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        srow.addWidget(self.sc_slider, 1); srow.addWidget(self.sc_label); v.addLayout(srow)
        self._sc_timer = QTimer(self); self._sc_timer.setSingleShot(True); self._sc_timer.timeout.connect(lambda: self.bar.set_scale_value(self.sc_slider.value()))
        self.sc_slider.valueChanged.connect(lambda val: (self.sc_label.setText(f"{val}%"), self._sc_timer.start(200)))
        prow = QHBoxLayout(); prow.setSpacing(6)
        for pct in (75, 100, 125, 150, 175):
            b = QPushButton(pct_text(pct)); b.setObjectName("act"); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, p=pct: self.sc_slider.setValue(p)); prow.addWidget(b)
        v.addLayout(prow)

        # ---- EKRANLAR ----
        v.addWidget(_title(tr("EKRANLAR")))
        self.multi_cb = QCheckBox(tr("Her ekranda ayrı çubuk göster"))
        self.multi_cb.toggled.connect(lambda on: self.bar.set_multi_monitor(on)); v.addWidget(self.multi_cb)
        self.multi_hint = _hint(); v.addWidget(self.multi_hint)
        self.reserve_cb = QCheckBox(tr("Pencereler çubuğun altına girmesin (çalışma alanını ayır)"))
        self.reserve_cb.toggled.connect(lambda on: self.bar.set_reserve_all(on)); v.addWidget(self.reserve_cb)
        v.addWidget(_hint(tr("İsteğe bağlı. Yalnızca çubuk ekranın üstüne/altına yapışıkken ve otomatik gizleme kapalıyken etkilidir; ekranın o kenarında tüm genişlikte bir şerit ayrılır.")))

        # ---- YEDEK ----
        v.addWidget(_title(tr("DİL")))
        self.lang_combo = QComboBox()
        for code, name in LANGUAGES: self.lang_combo.addItem(name, code)
        c2 = self.lang_combo.view().window(); c2.setWindowFlags(c2.windowFlags() | Qt.WindowType.NoDropShadowWindowHint)
        self.lang_combo.activated.connect(lambda i: self.bar.set_language(self.lang_combo.itemData(i)))
        v.addWidget(self.lang_combo)
        v.addWidget(_hint(tr("Dil değişikliği programı yeniden başlatınca uygulanır.")))

        v.addWidget(_title(tr("AYARLARI TAŞI")))
        yrow = QHBoxLayout(); yrow.setSpacing(8)
        b1 = QPushButton(tr("Ayarları dışa aktar…")); b2 = QPushButton(tr("Ayarları içe aktar…"))
        for b in (b1, b2): b.setObjectName("act"); b.setCursor(Qt.CursorShape.PointingHandCursor); yrow.addWidget(b)
        b1.clicked.connect(lambda _=False: self.bar.export_settings_dialog()); b2.clicked.connect(lambda _=False: self.bar.import_settings_dialog())
        v.addLayout(yrow)
        v.addWidget(_hint(tr("Kısayollar, simge sırası, tema, ölçek ve Başlat sabitlemeleri tek bir .zip dosyasına yazılır; yeni bilgisayarda içe aktarılır. İçe aktarmadan önce mevcut ayarların yedeği alınır.")))

        frow = QHBoxLayout(); frow.addStretch(1)
        reset = QPushButton(tr("Varsayılana dön")); close = QPushButton(tr("Kapat"))
        for b in (reset, close): b.setObjectName("act"); b.setCursor(Qt.CursorShape.PointingHandCursor); frow.addWidget(b)
        reset.clicked.connect(lambda _=False: self.bar.reset_appearance()); close.clicked.connect(lambda _=False: self.close())
        v.addLayout(frow)

    # ---- durum ----
    def _set(self, **kw):
        self.bar.set_theme_values(**kw); self._sync_theme()

    def _pick_custom(self):
        with self.bar.busy():
            c = QColorDialog.getColor(QColor(pal()["accent"]), None, tr("Vurgu rengi"))
        if c.isValid(): self._set(accent=c.name().lower(), accent_system=False)

    def _sync_theme(self):
        t = normalize_theme(self.bar.cfg.get("theme"))
        for k, b in self.mode_btns.items():
            b.blockSignals(True); b.setChecked(k == t["mode"]); b.blockSignals(False)
        for sw in self.swatches: sw.setChecked(sw.color.lower() == t["accent"].lower() and not t["accent_system"]); sw.update()
        self.sys_accent.blockSignals(True); self.sys_accent.setChecked(t["accent_system"]); self.sys_accent.blockSignals(False)
        self.op_slider.blockSignals(True); self.op_slider.setValue(t["opacity"]); self.op_slider.blockSignals(False); self.op_label.setText(f'{t["opacity"]}%')
        self.blur_combo.blockSignals(True); self.blur_combo.setCurrentIndex(max(0, self.blur_combo.findData(t["blur"]))); self.blur_combo.blockSignals(False)
        self.blur_hint.setText(self._blur_text(t["blur"]))

    @staticmethod
    def _blur_text(mode):
        names = {"none": tr("efekt yok"), "acrylic": tr("Akrilik"), "mica": "Mica"}
        if mode == "none": return tr("Efektler Windows'un yeni/belgelenmemiş özelliklerine dayanır; görünmüyorsa 'Yok' seçili bırak.")
        eff = blur.effective_mode(mode)
        if eff == mode: return tr("{0} etkin: pencerelerin arkası bulanık görünür (Saydamlığı düşürünce belirginleşir).").format(names[mode])
        if eff == "none": return tr("Bu Windows sürümünde {0} desteklenmiyor; efekt uygulanamıyor.").format(names[mode])
        return tr("Bu Windows sürümünde {0} desteklenmiyor; yerine {1} kullanılıyor.").format(names[mode], names[eff])

    def refresh(self):
        self._sync_theme()
        s = normalize_scale(self.bar.cfg.get("scale"))
        self.sc_slider.blockSignals(True); self.sc_slider.setValue(s); self.sc_slider.blockSignals(False); self.sc_label.setText(f"{s}%")
        n = len(QApplication.screens())
        self.multi_cb.blockSignals(True); self.multi_cb.setChecked(bool(self.bar.cfg.get("multi_monitor")) and n > 1); self.multi_cb.setEnabled(n > 1); self.multi_cb.blockSignals(False)
        code = self.bar.cfg.get("language") or lang()
        self.lang_combo.blockSignals(True); self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(code))); self.lang_combo.blockSignals(False)
        self.reserve_cb.blockSignals(True); self.reserve_cb.setChecked(self.bar.reserve_enabled()); self.reserve_cb.blockSignals(False)
        self.multi_hint.setText(tr("{0} ekran algılandı. Her ekran için çubuk konumu, yapışma ve otomatik gizleme ayrı tutulur.").format(n) if n > 1
                                else tr("Tek ekran algılandı; ikinci bir monitör bağlayınca bu seçenek açılır."))

    # ---- açma / olaylar ----
    def open_at(self, bar_rect):
        self._anchor = bar_rect; self.refresh(); self.adjustSize()
        g = self.bar.screen_geo(bar_rect); w, h = self.width(), self.height()
        x = max(g.left() + 8, min(bar_rect.center().x() - w // 2, g.right() - w - 8))
        y = bar_rect.top() - h - 10 if bar_rect.center().y() > g.center().y() else bar_rect.bottom() + 10
        self.move(x, max(g.top() + 8, min(y, g.bottom() - h - 8)))
        self.show(); self.raise_(); self.activateWindow()

    def hideEvent(self, e):
        import time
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
