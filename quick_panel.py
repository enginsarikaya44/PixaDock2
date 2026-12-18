"""Hızlı ayarlar paneli: Wi-Fi, Bluetooth, Rahatsız Etmeyin, ses, cihaz, parlaklık."""
import threading
import time
from PyQt6.QtCore import (QEvent, QRect, QRectF, QTimer, Qt, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import (QApplication, QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget)
from .icons import draw_icon
from .sysctl import (AudioCtl, WMI_BRIGHT_PS, ddc_get, ddc_set, dnd_enabled, parse_radio_output, radio_on, radio_script, run_ps, set_dnd, wifi_info)
from .widgets import IconButton
from .winapi import (VK_K, VK_WIN, combo, run)
from .theme import (pal, ss)
from .theme_core import lighten
from .themefx import (ThemeFx, ov_color, paint_panel)
from .i18n import pct as pct_text, tr


# ----------------------------- HIZLI AYARLAR PANELİ -----------------------------
QUICK_STYLE = """
QLabel { color: #eef2f7; }
QSlider::groove:horizontal { height: 6px; background: rgba(255,255,255,45); border-radius: 3px; }
QSlider::sub-page:horizontal { background: #4da3ff; border-radius: 3px; }
QSlider::handle:horizontal { background: #ffffff; width: 16px; height: 16px; margin: -5px 0; border-radius: 8px; }
QSlider::handle:horizontal:hover { background: #dbeafe; }
QComboBox { background: rgba(255,255,255,24); border: 1px solid rgba(255,255,255,45); border-radius: 10px;
            padding: 7px 12px; color: #ffffff; font-size: 12px; }
QComboBox:hover { background: rgba(255,255,255,36); }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url(%DOWN%); width: 10px; height: 10px; }
QComboBox QAbstractItemView { background: #1d222b; color: #eef2f7; border: 1px solid rgba(255,255,255,45);
            selection-background-color: rgba(255,255,255,45); outline: none; padding: 4px; }
QPushButton#link { background: transparent; border: none; color: #7cc2ff; font-size: 11px; padding: 4px 8px; }
QPushButton#link:hover { color: #ffffff; }
"""

class ToggleTile(QPushButton):
    """Win11 tarzı açık/kapalı karo: simge + başlık + alt yazı (+ isteğe bağlı sinyal çubukları)."""
    def __init__(self, kind, title):
        super().__init__()
        self.kind, self.title_text, self.sub, self.on, self.bars, self.hover = kind, title, "", False, None, False
        self.setFixedHeight(62); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setFlat(True)

    def set_state(self, on, sub, bars=None):
        self.on, self.sub, self.bars = bool(on), sub, bars; self.update()

    def enterEvent(self, e): self.hover = True; self.update()
    def leaveEvent(self, e): self.hover = False; self.update()

    def paintEvent(self, _):
        t = pal(); p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height(); r = QRectF(0.5, 0.5, w - 1, h - 1)
        on_fg = QColor(t["accent_text"]); off_fg = QColor(t["fg_strong"])
        if self.on:
            g = QLinearGradient(0, 0, 0, h)
            g.setColorAt(0, QColor(lighten(t["accent_hi"], 0.05) if self.hover else t["accent_hi"])); g.setColorAt(1, QColor(t["accent_lo"]))
            p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
        else:
            p.setBrush(ov_color(42 if self.hover else 26)); p.setPen(QPen(ov_color(40), 1))
        p.drawRoundedRect(r, 14, 14)
        draw_icon(p, self.kind, QRectF(14, (h - 24) / 2, 24, 24), tint=(t["accent_text"] if self.on else t["fg_strong"]))
        fx = 50; avail = int(w - fx - (34 if self.bars is not None else 12))
        f1 = QFont(); f1.setPixelSize(12); f1.setBold(True)
        p.setFont(f1); p.setPen(on_fg if self.on else off_fg)
        p.drawText(QRectF(fx, 11, avail, 18), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetrics(f1).elidedText(self.title_text, Qt.TextElideMode.ElideRight, avail))
        f2 = QFont(); f2.setPixelSize(10)
        sub = QColor(t["accent_text"] if self.on else t["fg2"]); sub.setAlpha(215 if self.on else 255)
        p.setFont(f2); p.setPen(sub)
        p.drawText(QRectF(fx, 31, avail, 16), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetrics(f2).elidedText(self.sub, Qt.TextElideMode.ElideRight, avail))
        if self.bars is not None:                      # sinyal çubukları (0-4)
            p.setPen(Qt.PenStyle.NoPen); base = h / 2 + 9
            for i in range(4):
                c = QColor(t["accent_text"] if self.on else t["fg_strong"]); c.setAlpha(255 if i < self.bars else 70)
                p.setBrush(c)
                bh = 4 + i * 3; p.drawRoundedRect(QRectF(w - 30 + i * 5.5, base - bh, 3.2, bh), 1, 1)

class QuickPanel(ThemeFx, QWidget):
    info_ready = pyqtSignal(dict)       # arka plan iş parçacıklarından gelen veri

    def __init__(self, bar):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.bar = bar; self.audio = AudioCtl(); self.last_hidden = 0.0; self._anchor = None
        self._radio = {"wifi": None, "bt": None}; self._pending = set()
        self._wifi = None; self._bmode = None; self._muted = False; self._n = 0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(380)
        ss(self, QUICK_STYLE)

        v = QVBoxLayout(self); v.setContentsMargins(20, 16, 20, 12); v.setSpacing(12)
        title = QLabel(tr("Hızlı ayarlar")); ss(title, "font-size:15px; font-weight:800; color:#ffffff;")
        v.addWidget(title)

        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(10)
        self.t_wifi = ToggleTile("wifi_g", "Wi-Fi"); self.t_bt = ToggleTile("bt_g", "Bluetooth")
        self.t_dnd = ToggleTile("moon_g", tr("Rahatsız Etmeyin")); self.t_cast = ToggleTile("cast_g", tr("Ekran yansıt"))
        self.t_cast.set_state(False, tr("Win+K ile bağlan"))
        for i, tile in enumerate((self.t_wifi, self.t_bt, self.t_dnd, self.t_cast)): grid.addWidget(tile, i // 2, i % 2)
        v.addLayout(grid)
        self.t_wifi.clicked.connect(lambda _=False: self._toggle_radio("wifi"))
        self.t_bt.clicked.connect(lambda _=False: self._toggle_radio("bt"))
        self.t_dnd.clicked.connect(lambda _=False: self._toggle_dnd())
        self.t_cast.clicked.connect(lambda _=False: (self.close(), combo(VK_WIN, VK_K)))

        vr = QHBoxLayout(); vr.setSpacing(8)
        self.mute_btn = IconButton("vol", tr("Sesi aç/kapat"), size=34, icon=22)
        self.mute_btn.clicked.connect(lambda _=False: self._toggle_mute())
        self.vol_slider = QSlider(Qt.Orientation.Horizontal); self.vol_slider.setRange(0, 100)
        self.vol_slider.valueChanged.connect(self._on_volume)
        self.vol_label = QLabel("--"); self.vol_label.setFixedWidth(40)
        self.vol_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        ss(self.vol_label, "font-size:12px; font-weight:700; color:#ffffff;")
        vr.addWidget(self.mute_btn); vr.addWidget(self.vol_slider, 1); vr.addWidget(self.vol_label)
        v.addLayout(vr)

        self.dev_title = QLabel(tr("Çıkış cihazı")); ss(self.dev_title, "font-size:10px; font-weight:700; color:#7cc2ff;")
        self.combo = QComboBox(); self.combo.activated.connect(self._on_device)
        c = self.combo.view().window(); c.setWindowFlags(c.windowFlags() | Qt.WindowType.NoDropShadowWindowHint)
        v.addWidget(self.dev_title); v.addWidget(self.combo)

        self.bright_box = QWidget(); br = QHBoxLayout(self.bright_box); br.setContentsMargins(0, 0, 0, 0); br.setSpacing(8)
        sun = IconButton("sun", tr("Parlaklık"), size=34, icon=22); sun.setCursor(Qt.CursorShape.ArrowCursor)
        self.bright_slider = QSlider(Qt.Orientation.Horizontal); self.bright_slider.setRange(0, 100)
        self.bright_slider.valueChanged.connect(self._on_bright)
        self.bright_label = QLabel("--"); self.bright_label.setFixedWidth(40)
        self.bright_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        ss(self.bright_label, "font-size:12px; font-weight:700; color:#ffffff;")
        br.addWidget(sun); br.addWidget(self.bright_slider, 1); br.addWidget(self.bright_label)
        v.addWidget(self.bright_box); self.bright_box.hide()

        foot = QHBoxLayout(); foot.setSpacing(0)
        # "||bağlantı": panel dar olduğu için İngilizcede kısa etiketler (çubuktaki "Bluetooth settings" ipucu ayrı anahtar)
        for text, uri in ((tr("Ses ayarları||bağlantı"), "ms-settings:sound"), (tr("Ağ ayarları||bağlantı"), "ms-settings:network-wifi"),
                          (tr("Bluetooth ayarları||bağlantı"), "ms-settings:bluetooth"), (tr("Ekran||bağlantı"), "ms-settings:display")):
            b = QPushButton(text); b.setObjectName("link"); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, u=uri: (self.close(), run("start " + u)))
            foot.addWidget(b)
        foot.addStretch(1); v.addLayout(foot)

        self._tick_t = QTimer(self); self._tick_t.timeout.connect(self._tick)
        self._bright_t = QTimer(self); self._bright_t.setSingleShot(True); self._bright_t.timeout.connect(self._apply_brightness)
        self.info_ready.connect(self._on_info)

    # ---- açma / konum ----
    def open_at(self, bar_rect):
        self._anchor = QRect(bar_rect); self._n = 0
        self.refresh(); self._place()
        self.show(); self.raise_(); self.activateWindow(); self._tick_t.start(800)

    def _place(self):
        if self._anchor is None: return
        self.adjustSize()
        g = self.bar.screen_geo(self._anchor); w, h = self.width(), self.height(); a = self._anchor
        x = max(g.left() + 8, min(a.center().x() - w // 2, g.right() - w - 8))
        y = a.top() - h - 10 if a.center().y() > g.center().y() else a.bottom() + 10
        self.move(x, max(g.top() + 8, min(y, g.bottom() - h - 8)))

    def refresh(self):
        self._refresh_volume(); self._fill_devices(); self._refresh_wifi(); self._update_tiles()
        threading.Thread(target=self._bg_read, daemon=True).start()

    def _bg_read(self):
        d = parse_radio_output(run_ps(radio_script())) or {}
        try: d["ddc"] = ddc_get()
        except Exception: d["ddc"] = None
        self.info_ready.emit(d)

    def _on_info(self, d):
        key = d.get("_done")
        if key:
            self._pending.discard(key)
            if "wifi" not in d and "bt" not in d: self._radio[key] = d.get("_prev")      # başarısız -> eski hâline dön
        for k in ("wifi", "bt"):
            if k in d and k not in self._pending: self._radio[k] = radio_on(d.get(k))
        ddc, wmi, pct = d.get("ddc"), d.get("wmi"), None
        if ddc:
            cur, mn, mx = ddc; pct = int(round((cur - mn) * 100.0 / (mx - mn))); self._bmode = "ddc"
        elif wmi is not None:
            pct = int(wmi); self._bmode = "wmi"
        if pct is not None and not self.bright_slider.isSliderDown():
            self.bright_slider.blockSignals(True); self.bright_slider.setValue(pct); self.bright_slider.blockSignals(False)
            self.bright_label.setText(pct_text(pct))
            if self.bright_box.isHidden():
                self.bright_box.show(); QTimer.singleShot(0, self._place)
        self._update_tiles()

    # ---- karolar ----
    def _refresh_wifi(self): self._wifi = wifi_info()

    def _update_tiles(self):
        w = self._wifi; radio = self._radio["wifi"]
        adapter = True if w is None else w[2]
        on = radio if radio is not None else bool(w and w[0])
        bars = None
        if not adapter and radio is None: on, sub = False, tr("Wi-Fi adaptörü yok")
        elif "wifi" in self._pending: sub = tr("Değiştiriliyor…")
        elif on:
            ssid = w[0] if w else None
            if ssid and w[1] is not None:
                q = w[1]; sub = f"{ssid} • {pct_text(q)}"; bars = 4 if q >= 75 else 3 if q >= 50 else 2 if q >= 25 else 1
            else: sub = ssid or tr("Bağlı değil")
        else: sub = tr("Kapalı")
        self.t_wifi.set_state(on, sub, bars)
        b = self._radio["bt"]
        self.t_bt.set_state(bool(b), tr("Değiştiriliyor…") if "bt" in self._pending else (tr("Açık||durum") if b else tr("Kapalı") if b is not None else tr("Okunuyor…")))
        d = dnd_enabled(); self.t_dnd.set_state(d, tr("Açık — afişler kapalı") if d else tr("Kapalı"))

    def _toggle_radio(self, key):
        if key in self._pending: return
        prev = self._radio[key]
        if prev is None and key == "wifi": prev = bool(self._wifi and self._wifi[0])
        target = not bool(prev)
        self._radio[key] = target; self._pending.add(key); self._update_tiles()
        kind = "WiFi" if key == "wifi" else "Bluetooth"
        def work():
            d = parse_radio_output(run_ps(radio_script(kind, "On" if target else "Off"))) or {}
            d["_done"] = key; d["_prev"] = prev
            self.info_ready.emit(d)
        threading.Thread(target=work, daemon=True).start()

    def _toggle_dnd(self):
        set_dnd(not dnd_enabled()); self._update_tiles()

    # ---- ses ----
    def _refresh_volume(self):
        vm = self.audio.get_volume()
        self.vol_slider.setEnabled(vm is not None); self.mute_btn.setEnabled(vm is not None)
        if vm is None:
            self.vol_label.setText("--"); return
        vol, self._muted = vm
        pct = int(round(vol * 100))
        if not self.vol_slider.isSliderDown():
            self.vol_slider.blockSignals(True); self.vol_slider.setValue(pct); self.vol_slider.blockSignals(False)
        self.vol_label.setText(pct_text(pct))
        self.mute_btn.kind = "volmute" if self._muted else "vol"; self.mute_btn.update()

    def _on_volume(self, val):
        self.audio.set_volume(val / 100.0); self.vol_label.setText(pct_text(val))
        if self._muted and val > 0:
            self.audio.set_mute(False); self._muted = False; self.mute_btn.kind = "vol"; self.mute_btn.update()

    def _toggle_mute(self):
        vm = self.audio.get_volume()
        if vm is None: return
        self.audio.set_mute(not vm[1]); self._refresh_volume()

    def _fill_devices(self):
        devs = self.audio.list_devices()
        self.combo.blockSignals(True); self.combo.clear(); cur = 0
        for i, (did, name, is_def) in enumerate(devs):
            self.combo.addItem(name, did)
            if is_def: cur = i
        if devs: self.combo.setCurrentIndex(cur)
        self.combo.blockSignals(False)
        self.combo.setVisible(bool(devs)); self.dev_title.setVisible(bool(devs))

    def _on_device(self, i):
        did = self.combo.itemData(i)
        if did and self.audio.set_default(did):
            QTimer.singleShot(300, lambda: (self._refresh_volume(), self._fill_devices()))

    # ---- parlaklık ----
    def _on_bright(self, val):
        self.bright_label.setText(pct_text(val)); self._bright_t.start(250)

    def _apply_brightness(self):
        val, mode = self.bright_slider.value(), self._bmode
        def work():
            if mode == "ddc": ddc_set(val)
            elif mode == "wmi": run_ps("$ErrorActionPreference='SilentlyContinue'\n" + WMI_BRIGHT_PS.replace("@VALUE@", str(int(val))), timeout=15)
        threading.Thread(target=work, daemon=True).start()

    # ---- döngü / olaylar ----
    def _tick(self):
        if not self.isVisible(): return
        self._n += 1; self._refresh_volume()
        if self._n % 6 == 0: self._refresh_wifi(); self._update_tiles()

    def hideEvent(self, e):
        self._tick_t.stop(); self.last_hidden = time.time(); super().hideEvent(e)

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
