"""Kabuk: uygulama düzeyindeki durum ve ortak parçalar.

Ayarlar (cfg), ortak açılır pencereler, arka plan yoklayıcıları, hava durumu, tema/ölçek uygulaması ve çubukların
(ekran başına bir tane olabilir) yaşam döngüsü burada yönetilir. `Taskbar` pencereleri yalnızca kendi ekranlarının
arayüzünden sorumludur; ortak şeylere `self.shell` üzerinden erişir.
"""
import json
import os
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

from . import backup
from .appearance_panel import AppearancePanel
from .bar import Taskbar
from .calc_popup import CalcPopup
from .calendar_popup import CalendarPopup
from . import fullscreen
from .config import CONFIG_FILE, LAT, LON
from .folder_popup import FolderPopup
from .icons import make_asset_pngs
from .media import BatteryPoller, MediaPoller
from .quick_panel import QuickPanel
from .settings_panel import SettingsPanel
from .shortcuts import migrate_item, migrate_pin
from .startmenu import StartMenu
from .sys_popup import SysPopup
from .sysmon import SysSampler
from .timer_popup import TimerPopup
from .theme import MENU_STYLE, pal, register_assets, set_scale, set_theme, ss
from .theme_core import make_palette, normalize_scale, normalize_theme
from .themefx import retheme_tree
from .update_ui import UpdateController
from .util import crash
from .version import APP_NAME
from .weather import WeatherPopup
from .widgets import set_animations
from . import i18n
from .i18n import tr


class Shell(QObject):
    weather_ready = pyqtSignal(str, int)         # (sıcaklık metni, hava kodu) — tüm çubuklara yayılır
    weather_full_ready = pyqtSignal(dict)        # ayrıntılı hava durumu verisi — hava durumu penceresine

    def __init__(self):
        super().__init__()
        register_assets(make_asset_pngs())
        self.cfg = self.load_cfg()
        self._busy = 0
        self.bars = []
        self._last_weather = ("--°", 0)
        self._pad_ext = []; self._bt_batt = []
        set_theme(self.cfg.get("theme")); set_scale(self.cfg.get("scale"))
        set_animations(self.cfg.get("anim", True))
        self._migrate_shortcuts()
        # ortak pencereler (hangi çubuktan açılırsa o çubuğun yanında görünür)
        self.start = StartMenu(self)
        self.weather_popup = WeatherPopup(self)
        self.calendar_popup = CalendarPopup(self)
        self.settings_panel = SettingsPanel(self)
        self.quick_panel = QuickPanel(self)
        self.folder_popup = FolderPopup(self)
        self.appearance = AppearancePanel(self)
        self.updater = UpdateController(self)
        self.timer_popup = TimerPopup(self)
        self.calc_popup = CalcPopup(self)
        self.sys_popup = SysPopup(self)
        self.sampler = SysSampler()
        self._game_paused = False
        self.weather_full_ready.connect(self.weather_popup.update_data)
        # ortak arka plan yoklayıcıları
        self.media = MediaPoller()
        self.pads_poller = BatteryPoller(); self.pads_poller.updated.connect(self._on_pad_data)
        self._weather_timer = QTimer(self); self._weather_timer.timeout.connect(self.fetch_weather)
        self._auto_timer = QTimer(self); self._auto_timer.timeout.connect(self._check_auto_theme)
        self._sys_timer = QTimer(self); self._sys_timer.timeout.connect(self._sample_sys)
        self._tick_timer = QTimer(self); self._tick_timer.timeout.connect(self._timer_tick)
        self._fs_timer = QTimer(self); self._fs_timer.timeout.connect(self._check_fullscreen)

    # ------------------------------------------------------------------ ayar dosyası
    def load_cfg(self):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def save_cfg(self):
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f: json.dump(self.cfg, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    @contextmanager
    def busy(self):
        """Menü/iletişim kutusu açıkken pencerelerin 'odak kaybı' ile kapanmasını ve otomatik gizlemeyi engeller."""
        self._busy += 1
        try: yield
        finally: self._busy -= 1

    def _migrate_shortcuts(self):
        """Eskiden .lnk yoluyla eklenmiş çubuk ve Başlat kayıtlarını gerçek hedeflerine çevirir (masaüstü kısayolu silinse de çalışsın)."""
        changed = False
        for it in self.cfg.get("custom", []): changed |= bool(migrate_item(it))
        for pin in self.cfg.get("pinned", []): changed |= bool(migrate_pin(pin))
        if changed: self.save_cfg()

    # ------------------------------------------------------------------ başlatma / kapatma
    def start_services(self):
        ss(QApplication.instance(), MENU_STYLE)
        self.sync_bars()
        self.media.start(); self.pads_poller.start()
        threading.Thread(target=self.start.scan, daemon=True).start()
        self.fetch_weather(); self._weather_timer.start(15 * 60_000); self._auto_timer.start(60_000)
        self._sys_timer.start(1000); self._fs_timer.start(1500)
        self.timer_changed()
        app = QApplication.instance()
        for sig in (app.screenAdded, app.screenRemoved, app.primaryScreenChanged): sig.connect(self._screens_changed)

    def shutdown(self):
        for t in ("_sys_timer", "_tick_timer", "_fs_timer"):
            if hasattr(self, t): getattr(self, t).stop()
        for b in self.bars: b.appbar_remove()
        self.media.stop(); self.pads_poller.stop()

    # ------------------------------------------------------------------ ekranlar / çubuklar
    def screen_geo(self, rect=None):
        """rect'in bulunduğu ekranın geometrisi (rect yoksa ana ekran)."""
        s = QApplication.screenAt(rect.center()) if rect is not None else None
        return (s or QApplication.primaryScreen()).geometry()

    def _screens_changed(self, *_):
        QTimer.singleShot(600, self.sync_bars)          # monitör bağlanıp çıkarken ayarlar oturana kadar bekle

    def sync_bars(self):
        """Ayara göre çubukları oluşturur/kapatır: kapalıyken tek çubuk, açıkken her ekranda bir çubuk."""
        screens, primary = QApplication.screens(), QApplication.primaryScreen()
        multi = bool(self.cfg.get("multi_monitor")) and len(screens) > 1
        if not multi:
            keep = self.bars[0] if self.bars else self._new_bar(primary, True, False)
            for b in self.bars[1:]: self._close_bar(b)
            keep.is_primary, keep.fixed_screen = True, False
            if keep._screen not in screens: keep._screen = primary
            self.bars = [keep]
        else:
            existing = {b._screen: b for b in self.bars if b._screen in screens}
            lst = []
            for s in screens:
                b = existing.pop(s, None) or self._new_bar(s, s is primary, True)
                b.is_primary, b.fixed_screen = (s is primary), True
                lst.append(b)
            for b in list(self.bars):                 # _close_bar listeyi değiştirir: kopya üzerinde dolaş
                if b not in lst: self._close_bar(b)
            self.bars = lst
        for b in self.bars: b.place()

    def _new_bar(self, screen, primary, fixed):
        b = Taskbar(self, screen, primary, fixed)
        self.bars.append(b)                              # Taskbar.__init__ sırasında bars[0] gerekebilir
        self.weather_ready.connect(b.set_weather)
        self.media.updated.connect(b.nowplaying.on_data)
        b.set_weather(*self._last_weather)
        b.apply_visibility(); b.poll_gamepad()
        b.place(); b.show()
        return b

    def _close_bar(self, b):
        for sig, slot in ((self.weather_ready, b.set_weather), (self.media.updated, b.nowplaying.on_data)):
            try: sig.disconnect(slot)
            except Exception: pass
        if b in self.bars: self.bars.remove(b)
        b.appbar_remove(); b.close(); b.deleteLater()

    # ------------------------------------------------------------------ çubuklara yayılan işlemler
    def rebuild(self, skip=None):
        for b in self.bars:
            if b is not skip: b.rebuild()

    def apply_visibility(self):
        for b in self.bars: b.apply_visibility()

    def app_defs(self): return self.bars[0].app_defs() if self.bars else []
    def ctrl_defs(self): return self.bars[0].ctrl_defs() if self.bars else []

    def set_item_visible(self, iid, on):
        hidden = list(self.cfg.get("hidden", []))
        if on and iid in hidden: hidden.remove(iid)
        if (not on) and iid not in hidden: hidden.append(iid)
        self.cfg["hidden"] = hidden; self.save_cfg()
        if iid.startswith("w:"): self.apply_visibility()
        else: self.rebuild()

    # ------------------------------------------------------------------ davranış seçenekleri
    OPTION_DEFAULTS = {"anim": True, "fs_hide": True, "game_mode": True, "timer_sound": True}

    def option(self, key):
        return bool(self.cfg.get(key, self.OPTION_DEFAULTS.get(key, False)))

    def set_option(self, key, on):
        """Çubuk ayarları → Davranış: simge animasyonları, tam ekranda gizleme, oyun modu, zamanlayıcı sesi."""
        self.cfg[key] = bool(on); self.save_cfg()
        if key == "anim": set_animations(on)
        if key in ("fs_hide", "game_mode"): self._check_fullscreen()

    # ------------------------------------------------------------------ tam ekran / oyun modu
    def _check_fullscreen(self):
        """Ön planda tam ekran bir uygulama/oyun varsa: o ekrandaki çubuk gizlenir (fs_hide) ve arka plan yoklamaları
        (çalan medya, gamepad pili, sistem göstergesi) duraklatılır (game_mode). Çıkınca her şey geri gelir."""
        hide, game = self.option("fs_hide"), self.option("game_mode")
        mon = fullscreen.fullscreen_monitor() if (hide or game) else None
        for b in self.bars:
            b.set_fullscreen_hidden(bool(hide and mon is not None and fullscreen.monitor_of(int(b.winId())) == mon))
        self.set_game_paused(bool(game and mon is not None))

    def set_game_paused(self, on):
        if on == self._game_paused: return
        self._game_paused = on
        if on: self.media.stop(); self.pads_poller.stop()
        else: self.media.start(); self.pads_poller.start()

    # ------------------------------------------------------------------ sistem göstergesi
    def _sysmon_needed(self):
        h = set(self.cfg.get("hidden", []))
        return self.sys_popup.isVisible() or ("w:sysmon" not in h and any(b.isVisible() for b in self.bars))

    def _sample_sys(self):
        if self._game_paused or not self._sysmon_needed(): return
        self.sample_now()

    def sample_now(self):
        snap = self.sampler.sample()
        for b in self.bars: b.sysmon.on_data(snap)
        self.sys_popup.on_data(snap, self.sampler.hist)

    # ------------------------------------------------------------------ zamanlayıcı
    def timer_changed(self):
        """Zamanlayıcı durumu değişti: çubuk rozetlerini güncelle, çalışıyorsa saniyede 4 kez ilerlet."""
        m = self.timer_popup.model
        if m.running and not self._tick_timer.isActive(): self._tick_timer.start(250)
        elif not m.running and self._tick_timer.isActive(): self._tick_timer.stop()
        for b in self.bars: b.update_timer_badge()

    def _timer_tick(self):
        self.timer_popup.tick()
        self.timer_changed()

    def timer_alert(self):
        """Geri sayım bitti: rozet kırmızı olur; tam ekran bir uygulama yoksa zamanlayıcı paneli odağı çalmadan açılır."""
        self.timer_changed()
        if self.timer_popup.isVisible() or not self.bars: return
        if fullscreen.fullscreen_monitor() is not None: return
        bar = next((b for b in self.bars if b.is_primary), self.bars[0])
        self.timer_popup.open_at(bar._tool_anchor("timer"), activate=False)

    def timer_reset(self):
        self.timer_popup.model.reset(); self.timer_popup.sync(); self.timer_changed()

    def _on_pad_data(self, d):
        if "gp" in d: self._pad_ext = d.get("gp") or []
        if "bt" in d: self._bt_batt = d.get("bt") or []
        for b in self.bars: b.poll_gamepad()

    # ------------------------------------------------------------------ hava durumu
    def weather_loc(self):
        w = self.cfg.get("weather_loc")
        if w and "lat" in w and "lon" in w: return w.get("name", "Konum"), float(w["lat"]), float(w["lon"])
        return "Malatya", LAT, LON

    def set_weather_location(self, name, lat, lon):
        self.cfg["weather_loc"] = {"name": name, "lat": lat, "lon": lon}; self.save_cfg()
        self.weather_popup.loc_label.setText("📍 " + name)
        self.fetch_weather()

    def fetch_weather(self):
        _n, lat, lon = self.weather_loc()
        def work():
            try:
                url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                       f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation"
                       f"&daily=weather_code,temperature_2m_max,temperature_2m_min&timezone=auto")
                with urllib.request.urlopen(url, timeout=8) as r:
                    data = json.load(r)
                c = data.get("current", {})
                temp = round(c.get("temperature_2m", 0))
                code = int(c.get("weather_code", 0))
                self._last_weather = (f"{temp}°", code)
                self.weather_ready.emit(f"{temp}°", code)
                self.weather_full_ready.emit(data)
            except Exception:
                self.weather_ready.emit("--°", 0)
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ tema / ölçek / ekranlar
    def windows(self):
        extra = [getattr(self, n, None) for n in ("timer_popup", "calc_popup", "sys_popup")]
        return list(self.bars) + [self.start, self.weather_popup, self.calendar_popup, self.folder_popup,
                                  self.settings_panel, self.quick_panel, self.appearance] + [w for w in extra if w is not None]

    def apply_theme(self):
        set_theme(self.cfg.get("theme"))
        ss(QApplication.instance(), MENU_STYLE)
        for w in self.windows(): retheme_tree(w)
        self.calendar_popup.apply_cal_theme(); self.calendar_popup._fix_cal_arrows()
        self.start.refresh_pins()
        if self.settings_panel.isVisible(): self.settings_panel.refresh()

    def set_theme_values(self, **kw):
        t = normalize_theme(self.cfg.get("theme")); t.update(kw)
        self.cfg["theme"] = normalize_theme(t); self.save_cfg(); self.apply_theme()

    def _check_auto_theme(self):
        """'Sistemle aynı' modunda Windows teması değişince çubuğu da güncelle."""
        t = normalize_theme(self.cfg.get("theme"))
        if t["mode"] != "auto" and not t["accent_system"]: return
        new = make_palette(t)
        if (new["mode"], new["accent"]) != (pal()["mode"], pal()["accent"]): self.apply_theme()

    def set_scale_value(self, pct):
        self.cfg["scale"] = normalize_scale(pct); self.save_cfg(); set_scale(self.cfg["scale"])
        for b in self.bars: b.apply_scale()

    def reserve_enabled(self):
        return any(bool(b.pcfg.get("reserve", False)) for b in self.bars)

    def set_reserve_all(self, on):
        """Çalışma alanını ayırma (isteğe bağlı, varsayılan kapalı): tüm çubuklara uygulanır."""
        for b in self.bars:
            b.pcfg["reserve"] = bool(on); b._ab_key = None
        self.save_cfg()
        for b in self.bars: b.place()

    RESTART_TEXTS = {
        "tr": ("Dil değişti", "Yeni dil, PixaDock yeniden başlatılınca uygulanır.\n\nŞimdi yeniden başlatılsın mı?"),
        "en": ("Language changed", "The new language takes effect after PixaDock restarts.\n\nRestart now?"),
    }

    def set_language(self, code):
        """Dili kaydeder ve yeniden başlatmayı önerir. Soru, yeni seçilen dilde sorulur."""
        code = code if code in dict(i18n.LANGUAGES) else i18n.DEFAULT_LANGUAGE
        if code == (self.cfg.get("language") or i18n.lang()): return
        self.cfg["language"] = code; self.save_cfg()
        title, body = self.RESTART_TEXTS[code]
        with self.busy():
            ans = QMessageBox.question(None, f"{APP_NAME} — {title}", body,
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes)
        if ans == QMessageBox.StandardButton.Yes: self.restart()

    def restart(self):
        hook = getattr(self, "restart_hook", None)
        if hook: hook()

    def set_multi_monitor(self, on):
        self.cfg["multi_monitor"] = bool(on); self.save_cfg(); self.sync_bars()

    def reset_appearance(self):
        self.cfg.pop("theme", None); self.cfg.pop("scale", None); self.save_cfg()
        set_scale(None); self.apply_theme()
        for b in self.bars: b.apply_scale()
        self.appearance.refresh()

    def apply_all(self):
        """Ayarlar topluca değişince (içe aktarma) her şeyi yeniden uygular."""
        set_scale(self.cfg.get("scale"))
        self.apply_theme()
        self.sync_bars()
        for b in self.bars: b.apply_scale()
        self.rebuild(); self.apply_visibility()
        sz = self.cfg.get("start_size")
        if isinstance(sz, list) and len(sz) == 2: self.start.resize(*sz)
        self.fetch_weather(); self.appearance.refresh()

    # ------------------------------------------------------------------ yedekleme
    def _message(self, icon, title, text):
        box = QMessageBox(); box.setIcon(icon); box.setWindowTitle(f"{APP_NAME} — {title}"); box.setText(text)
        box.setWindowFlag(box.windowFlags().WindowStaysOnTopHint, True)
        with self.busy(): box.exec()

    def export_settings_dialog(self):
        default = os.path.join(os.path.expanduser("~"), tr("PixaDock-ayarlar-{0}.zip").format(time.strftime('%Y%m%d')))
        with self.busy(): path, _ = QFileDialog.getSaveFileName(None, tr("Ayarları dışa aktar"), default, tr("PixaDock ayarları (*.zip)"))
        if not path: return
        if not path.lower().endswith(".zip"): path += ".zip"
        try:
            s = backup.export_settings(self.cfg, path)
        except Exception as e:
            self._message(QMessageBox.Icon.Warning, tr("Dışa aktarılamadı"), str(e)); return
        self._message(QMessageBox.Icon.Information, tr("Dışa aktarıldı"),
                      tr("{0}\n\n{1} ayar grubu, {2} kısayol kopyası").format(path, s['settings'], s['shortcuts']) + (tr(", kullanım sayaçları") if s["usage"] else "") +
                      tr(" kaydedildi.\nYeni bilgisayarda: sağ tık → Görünüm ve ayarlar → Ayarları içe aktar."))

    def import_settings_dialog(self):
        with self.busy(): path, _ = QFileDialog.getOpenFileName(None, tr("Ayarları içe aktar"), os.path.expanduser("~"), tr("PixaDock ayarları (*.zip)"))
        if not path: return
        with self.busy():
            ans = QMessageBox.question(None, tr("Ayarları içe aktar"), tr("Önce mevcut ayarlarının yedeği alınacak, sonra paketteki ayarlar uygulanacak.\n\nDevam edilsin mi?"),
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if ans != QMessageBox.StandardButton.Yes: return
        try:
            new_cfg, rep = backup.import_settings(path, self.cfg)
        except backup.BackupError as e:
            self._message(QMessageBox.Icon.Warning, tr("İçe aktarılamadı"), str(e)); return
        except Exception as e:
            crash(*sys.exc_info()); self._message(QMessageBox.Icon.Warning, tr("İçe aktarılamadı"), tr("Beklenmeyen hata: {0}").format(e)); return
        self.cfg.clear(); self.cfg.update(new_cfg)                      # aynı sözlük nesnesi kalsın (pencereler cfg'ye bu referansla bakar)
        self._migrate_shortcuts(); self.save_cfg(); self.apply_all()
        lines = [tr("{0} ayar grubu uygulandı").format(rep['settings']) + (tr(", {0} kısayol kopyası geri yüklendi").format(rep['shortcuts']) if rep["shortcuts"] else "") + "."]
        if rep["missing"]:
            lines.append(tr("\nBu bilgisayarda hedefi bulunamayan {0} kısayol var (eski konumdan taşınmamış olabilir):\n• ").format(len(rep['missing'])) + "\n• ".join(rep["missing"][:8]) + ("\n…" if len(rep["missing"]) > 8 else ""))
        if rep["skipped"]: lines.append(tr("\nGeçersiz olduğu için atlanan ayarlar: ") + ", ".join(rep["skipped"]))
        lines.append(tr("\nÖnceki ayarların yedeği:\n{0}").format(rep['backup']))
        self._message(QMessageBox.Icon.Information, tr("İçe aktarıldı"), "\n".join(lines))
