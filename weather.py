"""Hava durumu penceresi ve konum arama."""
import json
import threading
import urllib.request
from PyQt6.QtCore import (QEvent, QPoint, QRectF, QTimer, Qt, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget)
from datetime import datetime
from urllib.parse import quote
from .widgets import IconButton
from .theme import ss
from .themefx import (ThemeFx, paint_panel)
from .i18n import pct as pct_text, tr


WMO_WEATHER = {
    0: (tr("Güneşli / Açık"), "sun"),
    1: (tr("Çoğunlukla Açık"), "sun"),
    2: (tr("Parçalı Bulutlu"), "cloud"),
    3: (tr("Bulutlu"), "cloud"),
    45: (tr("Sisli"), "cloud"),
    48: (tr("Kırağılı Sis"), "cloud"),
    51: (tr("Hafif Çisenti"), "rain"),
    53: (tr("Çisenti"), "rain"),
    55: (tr("Yoğun Çisenti"), "rain"),
    61: (tr("Hafif Yağmur"), "rain"),
    63: (tr("Yağmurlu"), "rain"),
    65: (tr("Kuvvetli Yağmur"), "rain"),
    71: (tr("Hafif Kar"), "rain"),
    73: (tr("Kar Yağışlı"), "rain"),
    75: (tr("Yoğun Kar"), "rain"),
    77: (tr("Dolu / Taneli"), "rain"),
    80: (tr("Hafif Sağanak"), "rain"),
    81: (tr("Sağanak Yağış"), "rain"),
    82: (tr("Şiddetli Sağanak"), "rain"),
    85: (tr("Hafif Kar Sağanağı"), "rain"),
    86: (tr("Kuvvetli Kar Sağanağı"), "rain"),
    95: (tr("Gök Gürültülü Fırtına"), "rain"),
    96: (tr("Dolu ile Fırtına"), "rain"),
    99: (tr("Kuvvetli Dolu ve Fırtına"), "rain"),
}

class WeatherPopup(ThemeFx, QWidget):
    results_ready = pyqtSignal(list)

    def __init__(self, bar):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.NoDropShadowWindowHint)
        self.bar = bar
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(340, 430)

        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)

        top = QHBoxLayout()
        self.loc_label = QLabel("📍 Malatya")
        ss(self.loc_label, "font-size: 14px; font-weight: 700; color: #ffffff;")
        self.time_label = QLabel("--:--")
        ss(self.time_label, "font-size: 11px; color: #aab6c4;")
        top.addWidget(self.loc_label)
        top.addStretch(1)
        top.addWidget(self.time_label)
        v.addLayout(top)

        self._st = QTimer(self); self._st.setSingleShot(True); self._st.timeout.connect(self.do_search)
        self.search = QLineEdit(); self.search.setPlaceholderText(tr("Şehir ara…")); self.search.setFixedHeight(30)
        ss(self.search, "QLineEdit{background:rgba(255,255,255,20);border:1px solid rgba(255,255,255,40);"
                                  "border-radius:15px;padding:0 12px;color:#ffffff;font-size:12px;}"
                                  "QLineEdit:focus{border:1px solid rgba(120,190,255,210);}")
        self.search.textChanged.connect(lambda _t: self._st.start(450))
        self.search.returnPressed.connect(self.do_search)
        v.addWidget(self.search)
        self.res_list = QListWidget(self); self.res_list.hide()
        ss(self.res_list, "QListWidget{background:#1d222b;border:1px solid rgba(255,255,255,45);border-radius:10px;"
                                    "color:#eef2f7;font-size:12px;outline:none;padding:4px;}"
                                    "QListWidget::item{padding:6px 8px;border-radius:6px;}"
                                    "QListWidget::item:hover{background:rgba(255,255,255,35);}")
        self.res_list.itemClicked.connect(self._pick)
        self.results_ready.connect(self._show_results)

        card = QWidget(); card.setObjectName("wcard"); card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ss(card, "#wcard { background: rgba(255,255,255,18); border-radius: 12px; }")   # seçicili: içindeki etiketlere geçmesin
        clay = QHBoxLayout(card)
        clay.setContentsMargins(12, 10, 12, 10)
        clay.setSpacing(12)

        self.big_icon = IconButton("sun", size=52, icon=38)
        self.big_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        clay.addWidget(self.big_icon)

        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        self.temp_label = QLabel("--°")
        ss(self.temp_label, "font-size: 32px; font-weight: 800; color: #ffffff;")
        self.desc_label = QLabel(tr("Yükleniyor…"))
        ss(self.desc_label, "font-size: 12px; font-weight: 600; color: #7cc2ff;")
        self.feel_label = QLabel(tr("Hissedilen: --°"))
        ss(self.feel_label, "font-size: 11px; color: #aab6c4;")
        tbox.addWidget(self.temp_label)
        tbox.addWidget(self.desc_label)
        tbox.addWidget(self.feel_label)
        clay.addLayout(tbox)
        clay.addStretch(1)
        v.addWidget(card)

        grid = QGridLayout()
        grid.setSpacing(8)
        def mini_box(title, default_val):
            w = QWidget(); w.setObjectName("wmini"); w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            ss(w, "#wmini { background: rgba(255,255,255,14); border-radius: 8px; }")
            l = QVBoxLayout(w)
            l.setContentsMargins(10, 6, 10, 6)
            l.setSpacing(2)
            t = QLabel(title)
            ss(t, "font-size: 10px; color: #8fa0b5;")
            val = QLabel(default_val)
            ss(val, "font-size: 12px; font-weight: 700; color: #eef2f7;")
            l.addWidget(t)
            l.addWidget(val)
            return w, val

        w_hum, self.val_hum = mini_box(tr("💧 Nem"), "--%")
        w_wind, self.val_wind = mini_box(tr("💨 Rüzgar"), tr("-- km/s"))
        w_rain, self.val_rain = mini_box(tr("🌧️ Yağış"), "-- mm")
        w_range, self.val_range = mini_box(tr("🌡️ Günlük Aralık"), "--° / --°")
        grid.addWidget(w_hum, 0, 0)
        grid.addWidget(w_wind, 0, 1)
        grid.addWidget(w_rain, 1, 0)
        grid.addWidget(w_range, 1, 1)
        v.addLayout(grid)

        f_title = QLabel(tr("4 Günlük Tahmin"))
        ss(f_title, "font-size: 12px; font-weight: 700; color: #ffffff; margin-top: 4px;")
        v.addWidget(f_title)

        self.forecast_host = QWidget()
        self.forecast_lay = QVBoxLayout(self.forecast_host)
        self.forecast_lay.setContentsMargins(0, 0, 0, 0)
        self.forecast_lay.setSpacing(4)
        v.addWidget(self.forecast_host)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.close()
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self.close()
        else: super().keyPressEvent(e)

    def open_at(self, target_rect, bar_rect):
        g = self.bar.screen_geo(bar_rect); w, h = self.width(), self.height()
        cx = target_rect.center().x()
        x = max(g.left() + 8, min(cx - w // 2, g.right() - w - 8))
        y = bar_rect.top() - h - 10 if bar_rect.center().y() > g.center().y() else bar_rect.bottom() + 10
        y = max(g.top() + 8, min(y, g.bottom() - h - 8))
        self.res_list.hide(); self.search.clear()
        self.loc_label.setText("📍 " + self.bar.weather_loc()[0])
        self.move(x, y); self.show(); self.activateWindow()

    # ---- konum arama (Open-Meteo geocoding) ----
    def do_search(self):
        q = self.search.text().strip()
        if len(q) < 2:
            self.res_list.hide(); return
        def work():
            try:
                url = "https://geocoding-api.open-meteo.com/v1/search?name=%s&count=6&language=tr&format=json" % quote(q)
                with urllib.request.urlopen(url, timeout=8) as r:
                    res = json.load(r).get("results") or []
            except Exception:
                res = []
            self.results_ready.emit(res)
        threading.Thread(target=work, daemon=True).start()

    def _show_results(self, res):
        if not self.search.text().strip():
            self.res_list.hide(); return
        self.res_list.clear()
        if not res:
            it = QListWidgetItem(tr("Sonuç bulunamadı")); it.setFlags(Qt.ItemFlag.NoItemFlags); self.res_list.addItem(it)
        for r in res:
            name = r.get("name", "?"); parts = [name]
            if r.get("admin1") and r.get("admin1") != name: parts.append(r["admin1"])
            if r.get("country"): parts.append(r["country"])
            it = QListWidgetItem(", ".join(parts))
            it.setData(Qt.ItemDataRole.UserRole, (name, float(r["latitude"]), float(r["longitude"])))
            self.res_list.addItem(it)
        pt = self.search.mapTo(self, QPoint(0, self.search.height() + 2))
        self.res_list.setGeometry(pt.x(), pt.y(), self.search.width(), min(max(self.res_list.count(), 1), 6) * 30 + 12)
        self.res_list.raise_(); self.res_list.show()

    def _pick(self, item):
        d = item.data(Qt.ItemDataRole.UserRole)
        if not d: return
        self.res_list.hide(); self.search.clear()
        self.bar.set_weather_location(*d)

    def update_data(self, data):
        try:
            self.loc_label.setText("📍 " + self.bar.weather_loc()[0])
            c = data.get("current", {})
            temp = round(c.get("temperature_2m", 0))
            code = int(c.get("weather_code", 0))
            desc, kind = WMO_WEATHER.get(code, (tr("Hava Durumu"), "sun" if code <= 1 else "cloud" if code < 51 else "rain"))
            feel = round(c.get("apparent_temperature", temp))
            hum = round(c.get("relative_humidity_2m", 0))
            wind = round(c.get("wind_speed_10m", 0))
            rain = c.get("precipitation", 0.0)

            self.big_icon.kind = kind; self.big_icon.update()
            self.temp_label.setText(f"{temp}°")
            self.desc_label.setText(desc)
            self.feel_label.setText(tr("Hissedilen: {0}°").format(feel))
            self.time_label.setText(datetime.now().strftime("%H:%M"))
            self.val_hum.setText(pct_text(hum))
            self.val_wind.setText(tr("{0} km/s").format(wind))
            self.val_rain.setText(f"{rain} mm")

            d = data.get("daily", {})
            t_max = d.get("temperature_2m_max", [])
            t_min = d.get("temperature_2m_min", [])
            d_codes = d.get("weather_code", [])
            d_times = d.get("time", [])

            if t_max and t_min:
                self.val_range.setText(f"{round(t_min[0])}° / {round(t_max[0])}°")

            while self.forecast_lay.count():
                w = self.forecast_lay.takeAt(0).widget()
                if w: w.deleteLater()

            day_names = [tr("Pazartesi"), tr("Salı"), tr("Çarşamba"), tr("Perşembe"), tr("Cuma"), tr("Cumartesi"), tr("Pazar")]
            for i in range(min(4, len(t_max))):
                row = QWidget(); row.setObjectName("wrow"); row.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                ss(row, "#wrow { background: rgba(255,255,255,10); border-radius: 6px; }")
                rlay = QHBoxLayout(row)
                rlay.setContentsMargins(8, 4, 8, 4)
                
                try:
                    dt = datetime.fromisoformat(d_times[i])
                    dname = tr("Bugün") if i == 0 else tr("Yarın") if i == 1 else day_names[dt.weekday()]
                except Exception:
                    dname = tr("Gün {0}").format(i+1)

                c_code = int(d_codes[i]) if i < len(d_codes) else 0
                _cdesc, ckind = WMO_WEATHER.get(c_code, (tr("Açık||hava"), "sun"))

                d_lbl = QLabel(dname)
                d_lbl.setFixedWidth(85)
                ss(d_lbl, "font-size: 11px; font-weight: 600; color: #eef2f7;")
                
                ic_lbl = IconButton(ckind, size=22, icon=16)
                ic_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

                rg_lbl = QLabel(f"{round(t_min[i])}°  ——  {round(t_max[i])}°")
                rg_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                ss(rg_lbl, "font-size: 11px; color: #aab6c4;")

                rlay.addWidget(d_lbl)
                rlay.addWidget(ic_lbl)
                rlay.addStretch(1)
                rlay.addWidget(rg_lbl)
                self.forecast_lay.addWidget(row)
        except Exception:
            pass

    def paintEvent(self, _):
        paint_panel(self, 18)
