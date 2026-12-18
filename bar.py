"""Ana çubuk penceresi (Taskbar): yerleşim, ikonlar, menüler, zamanlayıcılar."""
import ctypes
import json
import os
import threading
import time
import urllib.request
import uuid
from PyQt6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, QTimer, Qt, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QCursor, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QToolTip, QWidget)
from contextlib import contextmanager
from datetime import datetime
from .autostart import (_set_autostart, autostart_enabled)
from .calendar_popup import CalendarPopup
from .config import (BOTTOM_MARGIN, CONFIG_FILE, HIDDEN_STRIP, LAT, LAUNCHERS, LON, SNAP_DISTANCE, USAGE_FILE)
from .folder_popup import FolderPopup
from .icons import letter_icon
from .icons_win import (get_file_icon, icon_from_location)
from .media import (BatteryPoller, MediaPoller, NowPlaying)
from .power import (gamepad_poll, merge_pads, pad_tooltip_lines)
from .shortcuts import (SHORTCUT_DIR, item_fields, migrate_item, migrate_pin, resolve_shortcut)
from .update_ui import UpdateController
from .version import __version__
from .qtbase import QMenu
from .quick_panel import QuickPanel
from .settings_panel import SettingsPanel
from .startmenu import StartMenu
from .theme import (STYLE, px, ss)
from .themefx import (ThemeFx, paint_panel)
from .util import _safe
from .weather import WeatherPopup
from .widgets import (BatteryWidget, IconButton, SysMonWidget, UsageMeter, act, sep)
from . import screenshot as shots
from .timers import short_badge
from .winapi import (ABE_BOTTOM, ABE_TOP, ABM_NEW, ABM_QUERYPOS, ABM_REMOVE, ABM_SETPOS, APPBARDATA, MONITORINFO, RECT, VK_K, VK_MUTE, VK_VOL_DOWN, VK_VOL_UP, VK_WIN, combo, launch_target, open_path, press, run, shell32, user32)
from .i18n import lang, tr


MONTHS_SHORT = {"tr": ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"],
                "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]}


def short_date(d, language=None):
    """Çubuktaki kısa tarih: Türkçe "11 Ara", İngilizce "Dec 11" (strftime'ın İngilizce ay adına bağlı kalmadan)."""
    code = language or lang()
    m = MONTHS_SHORT.get(code, MONTHS_SHORT["tr"])[d.month - 1]
    return f"{m} {d.day}" if code == "en" else f"{d.day} {m}"

class Taskbar(ThemeFx, QWidget):

    # ---- Shell'den devralınan ortak parçalar (her ekranın çubuğu ayrı bir örnektir) ----
    cfg = property(lambda s: s.shell.cfg)
    start = property(lambda s: s.shell.start)
    weather_popup = property(lambda s: s.shell.weather_popup)
    calendar_popup = property(lambda s: s.shell.calendar_popup)
    settings_panel = property(lambda s: s.shell.settings_panel)
    quick_panel = property(lambda s: s.shell.quick_panel)
    folder_popup = property(lambda s: s.shell.folder_popup)
    updater = property(lambda s: s.shell.updater)
    media = property(lambda s: s.shell.media)
    pads_poller = property(lambda s: s.shell.pads_poller)
    _pad_ext = property(lambda s: s.shell._pad_ext)
    _bt_batt = property(lambda s: s.shell._bt_batt)
    _busy = property(lambda s: s.shell._busy)

    def save_cfg(self): self.shell.save_cfg()
    def busy(self): return self.shell.busy()

    def screen_key(self):
        s = self._screen
        return s.name() if s is not None else "default"

    @property
    def pcfg(self):
        """Bu çubuğun konum ayarları (x, y, dock, autohide, reserve). Ana çubuk eski anahtarları kullanır;
        diğer ekranların çubukları ekran adıyla ayrı tutulur."""
        if self.is_primary: return self.shell.cfg
        return self.shell.cfg.setdefault("bars", {}).setdefault(self.screen_key(), {})

    timer_popup = property(lambda s: getattr(s.shell, "timer_popup", None))
    calc_popup = property(lambda s: getattr(s.shell, "calc_popup", None))
    sys_popup = property(lambda s: getattr(s.shell, "sys_popup", None))

    def apply_scale(self, rebuild=True):
        """Çubuğun ve ikonların boyutunu geçerli ölçeğe (Görünüm paneli) göre yeniden uygular."""
        self._root.setContentsMargins(px(14), px(8), px(14), px(8)); self._root.setSpacing(px(8))
        self.apps.setSpacing(px(4)); self.ctrl.setSpacing(px(2)); self.meters.setSpacing(px(12))
        for s in self._seps: s.setFixedHeight(px(28))
        self._wbox.setContentsMargins(px(4), px(2), px(4), px(2)); self._wbox.setSpacing(px(4))
        self.wicon.set_scaled(28, 20)
        ss(self.wtext, f"font-size:{px(13)}px; font-weight:700; color:#ffffff;")
        ss(self.clock, f"font-size:{px(13)}px; font-weight:700; color:#ffffff; padding:{px(2)}px {px(4)}px;")
        self.battery.apply_scale(); self.nowplaying.apply_scale(); self.sysmon.apply_scale()
        if rebuild: self.rebuild(); self.load_usage()
        QTimer.singleShot(30, self.place)

    def open_appearance(self):
        ap = self.shell.appearance
        if ap.isVisible(): ap.close(); return
        ap.open_at(self.frameGeometry())

    def __init__(self, shell, screen=None, primary=True, fixed=False):
        super().__init__()
        self.shell = shell                       # ortak durum ve pencereler (Shell)
        self.is_primary = primary                # ana ekranın çubuğu eski ayar anahtarlarını (x, y, dock...) kullanır
        self.fixed_screen = fixed                # çoklu monitörde çubuk kendi ekranına bağlıdır
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True); ss(self, STYLE)
        self._drag = None; self._hidden = False; self._leave = 0; self._screen = screen
        self._fs_hidden = False                  # tam ekran bir uygulama/oyun açıkken gizlendi
        self._timer_btn = None
        self._ab_on = False; self._ab_delta = 0; self._ab_key = None
        self.anim = QPropertyAnimation(self, b"pos", self); self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._dh_timer = QTimer(self); self._dh_timer.setSingleShot(True)
        self._dh_timer.timeout.connect(lambda: None if self.start.isVisible() else self.open_start(True))
        self._seps = []

        def sp():
            s = sep(True); self._seps.append(s); return s
        root = QHBoxLayout(self); self._root = root
        self.apps = QHBoxLayout(); self.ctrl = QHBoxLayout(); self.meters = QHBoxLayout()
        root.addLayout(self.apps)
        root.addWidget(sp())
        root.addLayout(self.meters)
        self.sep_m = sp(); root.addWidget(self.sep_m)
        root.addLayout(self.ctrl)
        root.addWidget(sp())
        self.nowplaying = NowPlaying(); self.sep_np = sp(); root.addWidget(self.nowplaying); root.addWidget(self.sep_np)
        self.nowplaying.size_changed.connect(lambda: QTimer.singleShot(50, self.place))

        self.sysmon = SysMonWidget(); self.sysmon.clicked.connect(self.open_sys); root.addWidget(self.sysmon)
        self.battery = BatteryWidget(); root.addWidget(self.battery)

        # hava durumu saatin yanında (tıklayınca ayrıntılı pencere)
        self.wbtn = QWidget(); self.wbtn.setCursor(Qt.CursorShape.PointingHandCursor); self.wbtn.setToolTip(tr("Hava durumu"))
        self.wbtn.mousePressEvent = lambda e: self.toggle_weather() if e.button() == Qt.MouseButton.LeftButton else None
        self._wbox = QHBoxLayout(self.wbtn)
        self.wicon = IconButton("sun", size=28, icon=20, scalable=True)
        self.wicon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.wtext = QLabel("--°")
        self._wbox.addWidget(self.wicon); self._wbox.addWidget(self.wtext)
        root.addWidget(self.wbtn)

        self.clock = QLabel(); self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clock.setCursor(Qt.CursorShape.PointingHandCursor); self.clock.setToolTip(tr("Takvim"))
        self.clock.mousePressEvent = lambda e: self.toggle_calendar() if e.button() == Qt.MouseButton.LeftButton else None
        root.addWidget(self.clock)

        self.apply_scale(rebuild=False)           # ölçeğe bağlı boyut, boşluk ve yazı tipleri
        self.rebuild()
        QTimer(self, timeout=self.tick).start(1000)
        QTimer(self, timeout=self.load_usage).start(30_000)
        QTimer(self, timeout=self.refresh_battery).start(30_000)
        QTimer(self, timeout=self.autohide_tick).start(120)
        QTimer(self, timeout=self.poll_gamepad).start(5_000)
        self.tick(); self.load_usage(); self.refresh_battery()

    def exec_menu(self, m, pos):
        with self.busy(): m.exec(pos)

    # ---- ayar dosyası ----
    # ---- ikon tanımları ----
    # (id, ikon türü, ipucu, tıklama fonksiyonu, harf, özel kısayol kaydı, qicon)
    def app_defs(self):
        d = []
        for k, tip, cmd in LAUNCHERS:
            cb = self.toggle_start if k == "win" else (lambda c=cmd: run(c))
            d.append((f"app:{k}", k, tip, cb, None, None, None))
        for it in self.cfg.get("custom", []):
            path = it.get("path", "")
            is_dir = (it.get("kind") == "dir") or os.path.isdir(path)
            qic = None
            try:
                if it.get("icon_path"): qic = icon_from_location(it["icon_path"], it.get("icon_index", 0))   # kısayolun özel ikonu
                if qic is None: qic = get_file_icon(path)
            except Exception:
                qic = None
            if qic is None and path.lower().endswith(".lnk"): qic = letter_icon(it["name"])
            kind = "folder_blue" if is_dir else "file"
            letter = (it["name"][:1].upper() or None) if (kind == "folder_blue" and not qic) else None
            if is_dir:
                cb = lambda p=path, nm=it["name"], iid=it["id"]: self.toggle_folder_popup(p, nm, iid)
            else:
                cb = lambda p=path, a=it.get("args", ""), c=it.get("cwd", ""): launch_target(p, a, c)
            d.append((it["id"], kind, f'{it["name"]}\n{path}', cb,
                      letter, it, qic))
        return d

    def ctrl_defs(self):
        return [
            ("quick", "sliders",   tr("Hızlı ayarlar (ses, ağ, parlaklık…)"), self.open_quick, None, None, None),
            ("bt",    "bluetooth", tr("Bluetooth ayarları"),              lambda: run("start ms-settings:bluetooth"), None, None, None),
            ("wifi",  "wifi",      tr("Wi-Fi ağları"),                    lambda: run("start ms-settings:network-wifi"), None, None, None),
            ("cast",  "cast",      tr("Ekran yansıt (Win+K)"),            lambda: combo(VK_WIN, VK_K), None, None, None),
            ("mute",  "vol",       tr("Sesi aç/kapat  •  Tekerlek: ses"), lambda: press(VK_MUTE), None, None, None),
            ("voldn", "voldn",     tr("Sesi kıs"),                        lambda: press(VK_VOL_DOWN), None, None, None),
            ("volup", "volup",     tr("Sesi aç"),                         lambda: press(VK_VOL_UP), None, None, None),
            ("timer", "timer",     tr("Zamanlayıcı (geri sayım, Pomodoro, kronometre)"), self.open_timer, None, None, None),
            ("calc",  "calc",      tr("Hesap makinesi"),                  self.open_calc, None, None, None),
            ("shot",  "shot",      tr("Ekran görüntüsü (bölge seç)\nSağ tık: diğer seçenekler"), self.take_region, None, None, None),
        ]

    def ordered(self, name, defs):
        hidden = set(self.cfg.get("hidden", []))
        saved = list(self.cfg.get("order", {}).get(name, []))
        if saved:
            prev = None
            for d in defs:
                if d[0] not in saved and not d[0].startswith("custom:") and prev in saved:
                    saved.insert(saved.index(prev) + 1, d[0])
                prev = d[0]
        by = {d[0]: d for d in defs}
        out = [by[i] for i in saved if i in by] + [d for d in defs if d[0] not in saved]
        return [d for d in out if d[0] not in hidden]

    def rebuild(self):
        self._bt_btn = None; self._timer_btn = None
        for strip in (self.apps, self.ctrl):
            while strip.count():
                w = strip.takeAt(0).widget()
                if w: w.hide(); w.deleteLater()
        for name, strip, defs, size, icon in (("apps", self.apps, self.app_defs(), 38, 24),
                                              ("ctrl", self.ctrl, self.ctrl_defs(), 34, 22)):
            for item in self.ordered(name, defs):
                iid, kind, tip, cb, letter, custom = item[0], item[1], item[2], item[3], item[4], item[5]
                qic = item[6] if len(item) > 6 else None
                b = IconButton(kind, tip, size=size, icon=icon, letter=letter, qicon=qic, scalable=True)
                b.item_id, b.strip, b.strip_name, b.custom, b.reorder = iid, strip, name, custom, True
                b.clicked.connect(lambda _=False, f=cb: f())
                if iid == "mute":
                    b.wheelEvent = lambda e: press(VK_VOL_UP if e.angleDelta().y() > 0 else VK_VOL_DOWN)
                if iid == "bt":
                    self._bt_btn = b
                if iid == "timer":
                    self._timer_btn = b
                strip.addWidget(b)
        self.update_timer_badge()
        QTimer.singleShot(30, self.place)

    # ---- Gamepad izleme ----
    def poll_gamepad(self):
        """XInput ile gamepad bağlantısını ve pil seviyesini yoklar; bt butonunu günceller."""
        btn = getattr(self, "_bt_btn", None)
        if btn is None or not btn.isVisible(): return
        pads = merge_pads(gamepad_poll(), getattr(self, "_pad_ext", None), getattr(self, "_bt_batt", None))
        btn.gamepad_pads = pads
        base_tip = tr("Bluetooth ayarları")
        lines = pad_tooltip_lines(pads)
        btn.setToolTip(base_tip + "\n" + "\n".join(lines) if lines else base_tip)
        btn.update()

    # ---- Hava Durumu & Takvim & Başlat & Klasör Popup ----
    def find_app_btn(self, item_id):
        for i in range(self.apps.count()):
            w = self.apps.itemAt(i).widget()
            if w is not None and w.item_id == item_id:
                return w
        return None

    @_safe
    def toggle_folder_popup(self, path, name, item_id):
        norm = os.path.normpath(path)
        if self.folder_popup.isVisible() and self.folder_popup.root_path == norm:
            self.folder_popup.close(); return
        if time.time() - self.folder_popup.last_hidden < 0.25 and self.folder_popup.root_path == norm:
            return
        if self.weather_popup.isVisible(): self.weather_popup.close()
        if self.calendar_popup.isVisible(): self.calendar_popup.close()
        if self.start.isVisible(): self.start.close()
        btn = self.find_app_btn(item_id)
        trect = QRect(btn.mapToGlobal(QPoint(0, 0)), btn.size()) if btn else self.frameGeometry()
        self.folder_popup.open_folder(norm, name, trect, self.frameGeometry())

    # ---- araçlar: zamanlayıcı, hesap makinesi, sistem, ekran görüntüsü ----
    def _tool_anchor(self, item_id=None):
        btn = None
        if item_id:
            for i in range(self.ctrl.count()):
                w = self.ctrl.itemAt(i).widget()
                if w is not None and w.item_id == item_id: btn = w
        r = self.frameGeometry()
        if btn is not None:                         # panel simgenin hizasında açılsın (çubuğun üst/alt kenarına göre)
            c = btn.mapToGlobal(btn.rect().center()); r = QRect(c.x() - 1, r.top(), 2, r.height())
        return r

    def open_timer(self):
        if self.timer_popup is not None: self.timer_popup.toggle_at(self._tool_anchor("timer"))

    def open_calc(self):
        if self.calc_popup is not None: self.calc_popup.toggle_at(self._tool_anchor("calc"))

    def open_sys(self):
        p = self.sys_popup
        if p is None: return
        c = self.sysmon.mapToGlobal(self.sysmon.rect().center()); r = self.frameGeometry()
        p.toggle_at(QRect(c.x() - 1, r.top(), 2, r.height()))
        if p.isVisible(): self.shell.sample_now()

    def update_timer_badge(self):
        """Zamanlayıcı simgesine kalan süre rozeti ve ilerleme halkası (çalışırken / duraklatılmışken)."""
        btn, tp = self._timer_btn, self.timer_popup
        if btn is None or tp is None: return
        m = tp.model; base = tr("Zamanlayıcı (geri sayım, Pomodoro, kronometre)")
        if not m.active():
            btn.set_status(None, "", False); btn.setToolTip(base); return
        if m.mode == "stopwatch":
            badge = str(int(m.elapsed() // 60)) + "m" if m.elapsed() >= 60 else f"{int(m.elapsed())}s"
            btn.set_status(None, badge, False)
        else:
            btn.set_status(m.progress(), "0" if m.finished else short_badge(m.remaining()), m.finished)
        state = tr("Süre doldu!") if m.finished else (m.display() + ("" if m.running else "  " + tr("(duraklatıldı)")))
        btn.setToolTip(base + "\n" + state)

    def take_region(self):
        """Windows Ekran Alıntısı ile bölge seçer; seçilen alan panoya kopyalanır (Win+Shift+S ile aynı)."""
        for w in (self.start, self.weather_popup, self.calendar_popup, self.folder_popup, self.quick_panel):
            if w.isVisible(): w.close()
        QTimer.singleShot(180, lambda: run("start " + shots.REGION_URI))

    @_safe
    def save_screen(self):
        """Çubuğun bulunduğu ekranın görüntüsünü Resimler\\Ekran Görüntüleri'ne PNG olarak kaydeder ve panoya kopyalar."""
        scr = self._screen if (self._screen is not None and self._screen in QApplication.screens()) else QApplication.primaryScreen()
        def grab():
            pm = scr.grabWindow(0)
            folder = shots.shots_dir(); os.makedirs(folder, exist_ok=True)
            path = shots.unique_path(folder, shots.shot_filename())
            ok = pm.save(path, "PNG")
            QApplication.clipboard().setPixmap(pm)
            btn = next((self.ctrl.itemAt(i).widget() for i in range(self.ctrl.count())
                        if self.ctrl.itemAt(i).widget() is not None and self.ctrl.itemAt(i).widget().item_id == "shot"), None)
            at = btn.mapToGlobal(btn.rect().topLeft()) if btn is not None else self.frameGeometry().topLeft()
            QToolTip.showText(at, (tr("Kaydedildi ve panoya kopyalandı:\n{0}").format(path) if ok else tr("Görüntü kaydedilemedi.")), self)
        QTimer.singleShot(250, grab)                      # menü kapansın, ekrana yansımasın

    def set_fullscreen_hidden(self, on):
        """Tam ekran uygulama/oyun bu çubuğun ekranındayken çubuğu gizler; çıkınca geri getirir."""
        if on and not self._fs_hidden:
            self._fs_hidden = True; self.hide()
        elif not on and self._fs_hidden:
            self._fs_hidden = False; self.show(); self.place()

    def toggle_weather(self):
        if self.weather_popup.isVisible():
            self.weather_popup.close(); return
        if self.calendar_popup.isVisible(): self.calendar_popup.close()
        if self.folder_popup.isVisible(): self.folder_popup.close()
        self.weather_popup.open_at(self.wbtn.frameGeometry(), self.frameGeometry())

    def toggle_calendar(self):
        if self.calendar_popup.isVisible():
            self.calendar_popup.close(); return
        if self.weather_popup.isVisible(): self.weather_popup.close()
        if self.folder_popup.isVisible(): self.folder_popup.close()
        self.calendar_popup.open_at(self.clock.frameGeometry(), self.frameGeometry())

    def start_button(self):
        btn = None
        for i in range(self.apps.count()):
            w = self.apps.itemAt(i).widget()
            if w is not None and w.item_id == "app:win": btn = w
        return btn

    def over_start(self, pt):
        btn = self.start_button()
        return bool(btn) and QRect(btn.mapTo(self, QPoint(0, 0)), btn.size()).contains(pt)

    def toggle_start(self):
        if self.start.isVisible(): self.start.close(); return
        if time.time() - self.start.last_hidden < 0.3: return   # aynı tıklamayla kapanıp açılmasın
        self.open_start()

    def open_start(self, keep=False):
        if self.folder_popup.isVisible(): self.folder_popup.close()
        btn = self.start_button()
        cx = btn.mapToGlobal(btn.rect().center()).x() if btn else self.frameGeometry().center().x()
        self.start.open_at(cx, self.frameGeometry(), keep)

    # ---- sürükle-bırak ile sıralama ----
    def reorder(self, btn, gx):
        strip = btn.strip
        others = [strip.itemAt(i).widget() for i in range(strip.count()) if strip.itemAt(i).widget() is not btn]
        idx = sum(1 for w in others if w.mapToGlobal(QPoint(w.width() // 2, 0)).x() < gx)
        if idx != strip.indexOf(btn):
            strip.removeWidget(btn); strip.insertWidget(idx, btn)
            self.layout().activate()

    def order_changed(self, btn):
        ids = [btn.strip.itemAt(i).widget().item_id for i in range(btn.strip.count())]
        self.cfg.setdefault("order", {})[btn.strip_name] = ids; self.save_cfg(); self.shell.rebuild(skip=self)

    # ---- kısayol ekleme / kaldırma ----
    @_safe
    def add_custom(self, path):
        path = os.path.normpath(path)
        name = os.path.basename(path.rstrip("\\/")) or path
        if os.path.isfile(path): name = os.path.splitext(name)[0]
        item = {"id": "custom:" + uuid.uuid4().hex[:8], "name": name}
        res = resolve_shortcut(path)             # .lnk ise: kayıt kısayola değil gerçek hedefe (ör. .exe) bağlanır
        if res:
            item.update({"path": res["path"], "kind": res["kind"]}); item.update(item_fields(res))
        else:
            item.update({"path": path, "kind": "dir" if os.path.isdir(path) else "file"})
        if any(i.get("path") == item["path"] and i.get("args", "") == item.get("args", "") for i in self.cfg.get("custom", [])): return
        self.cfg.setdefault("custom", []).append(item)
        self.save_cfg(); self.shell.rebuild()

    @_safe
    def add_folder(self):
        with self.busy(): d = QFileDialog.getExistingDirectory(self, tr("Kısayol için klasör seç"))
        if d: self.add_custom(d)

    @_safe
    def add_file(self):
        with self.busy(): f, _ = QFileDialog.getOpenFileName(self, tr("Kısayol için dosya / uygulama seç"))
        if f: self.add_custom(f)

    def rename_custom(self, it):
        with self.busy(): text, ok = QInputDialog.getText(self, tr("Adı değiştir"), tr("Yeni ad:"), text=it["name"])
        if ok and text.strip():
            it["name"] = text.strip(); self.save_cfg(); self.shell.rebuild()

    def remove_custom(self, iid):
        self.cfg["custom"] = [i for i in self.cfg.get("custom", []) if i["id"] != iid]
        self.save_cfg(); self.shell.rebuild()

    def hide_item(self, iid):
        self.cfg.setdefault("hidden", []).append(iid); self.save_cfg(); self.shell.rebuild()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()

    def dragMoveEvent(self, e):
        e.acceptProposedAction()
        if self.over_start(e.position().toPoint()) and not self.start.isVisible():
            if not self._dh_timer.isActive(): self._dh_timer.start(500)   # Başlat'ın üstünde bekleyince menü açılır (açık tutulur)
        else:
            self._dh_timer.stop()

    def dragLeaveEvent(self, e): self._dh_timer.stop()

    def dropEvent(self, e):
        self._dh_timer.stop()
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if self.over_start(e.position().toPoint()):      # Başlat ikonuna bırakılırsa Başlat'a sabitle
            self.start.pin_paths(paths); self.open_start()
        else:                                            # çubuğun başka yerine bırakılırsa çubuğa kısayol
            for p in paths: self.add_custom(p)
        e.acceptProposedAction()

    # ---- konum / yapışma / otomatik gizleme ----
    def screen_geo(self):
        s = self._screen
        if s is None or s not in QApplication.screens(): s = QApplication.primaryScreen()
        return s.geometry()

    def dock_mode(self): return self.pcfg.get("dock", "none")

    def autohide_active(self):
        return bool(self.pcfg.get("autohide")) and self.dock_mode() in ("top", "bottom")

    def shown_pos(self):
        mode = self.dock_mode(); w, h = self.width(), self.height(); pc = self.pcfg
        if mode in ("top", "bottom"):
            g = self.screen_geo()
            x = pc["x"] if "x" in pc else g.x() + (g.width() - w) // 2
            x = max(g.left(), min(x, g.right() + 1 - w))
            d = self._ab_delta   # Windows görev çubuğu gibi başka bir appbar varsa onun üstünde/altında dur
            return QPoint(x, g.top() + d if mode == "top" else g.bottom() + 1 - h - d)
        if "x" in pc and "y" in pc:
            pt = QPoint(pc["x"], pc["y"]); s = QApplication.screenAt(pt)
            if s is not None and (not self.fixed_screen or s is self._screen):
                if not self.fixed_screen: self._screen = s
                return pt
        s = self._screen if (self.fixed_screen and self._screen is not None) else QApplication.primaryScreen()
        g = s.geometry(); self._screen = s
        return QPoint(g.x() + (g.width() - w) // 2, g.y() + g.height() - h - BOTTOM_MARGIN)

    def hidden_pos(self):
        sp = self.shown_pos(); g = self.screen_geo()
        if self.dock_mode() == "bottom": return QPoint(sp.x(), g.bottom() + 1 - HIDDEN_STRIP)
        return QPoint(sp.x(), g.top() - self.height() + HIDDEN_STRIP)

    def place(self, reset=False):
        self.adjustSize()
        if reset:
            self.pcfg.pop("x", None); self.pcfg.pop("y", None); self.pcfg["dock"] = "none"; self.pcfg["autohide"] = False
            self._hidden = False
        self.appbar_update()
        self.anim.stop()
        self.move(self.hidden_pos() if (self._hidden and self.autohide_active()) else self.shown_pos())
        self.update()

    def appbar_remove(self):
        if os.name != "nt" or not self._ab_on: return
        abd = APPBARDATA(); abd.cbSize = ctypes.sizeof(abd); abd.hWnd = int(self.winId())
        shell32.SHAppBarMessage(ABM_REMOVE, ctypes.byref(abd))
        self._ab_on = False; self._ab_delta = 0; self._ab_key = None

    def appbar_update(self):
        """Kenara yapışıkken Windows'tan o şeridi ayırmasını ister (maksimize pencereler üstüne girmez).
        Otomatik gizleme açıkken veya serbest modda ayrılmaz."""
        want = (os.name == "nt" and self.pcfg.get("reserve", False) and not self.pcfg.get("autohide")
                and self.dock_mode() in ("top", "bottom"))
        if not want:
            self.appbar_remove(); return
        try:
            hwnd = int(self.winId())
            hmon = user32.MonitorFromWindow(hwnd, 2)   # MONITOR_DEFAULTTONEAREST
            mi = MONITORINFO(); mi.cbSize = ctypes.sizeof(mi)
            if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)): return
            mode = self.dock_mode(); dpr = self.devicePixelRatioF()
            thick = int(round(self.height() * dpr)); m = mi.rcMonitor
            key = (mode, thick, m.left, m.top, m.right, m.bottom)
            if key == self._ab_key and self._ab_on: return
            abd = APPBARDATA(); abd.cbSize = ctypes.sizeof(abd); abd.hWnd = hwnd
            if not self._ab_on:
                abd.uCallbackMessage = 0x8001
                shell32.SHAppBarMessage(ABM_NEW, ctypes.byref(abd)); self._ab_on = True
            abd.uEdge = ABE_TOP if mode == "top" else ABE_BOTTOM
            abd.rc = RECT(m.left, m.top, m.right, m.bottom)
            shell32.SHAppBarMessage(ABM_QUERYPOS, ctypes.byref(abd))
            if mode == "bottom": abd.rc.top = abd.rc.bottom - thick
            else: abd.rc.bottom = abd.rc.top + thick
            shell32.SHAppBarMessage(ABM_SETPOS, ctypes.byref(abd))
            delta = (m.bottom - abd.rc.bottom) if mode == "bottom" else (abd.rc.top - m.top)
            self._ab_delta = int(round(delta / dpr)); self._ab_key = key
        except Exception:
            pass

    def set_reserve(self, on):
        self.pcfg["reserve"] = bool(on); self.save_cfg(); self._ab_key = None; self.place()

    def slide(self, pt):
        self.anim.stop(); self.anim.setDuration(160)
        self.anim.setStartValue(self.pos()); self.anim.setEndValue(pt); self.anim.start()

    def set_dock(self, mode):
        self.pcfg["dock"] = mode
        if mode == "none": self.pcfg["autohide"] = False
        self._hidden = False; self.save_cfg(); self.place()

    def set_autohide(self, on):
        self.pcfg["autohide"] = bool(on)
        if on and self.dock_mode() == "none": self.pcfg["dock"] = "bottom"
        self._hidden = False; self.save_cfg(); self.place()

    def autohide_tick(self):
        if not self.autohide_active():
            if self._hidden: self._hidden = False; self.slide(self.shown_pos())
            return
        pos = QCursor.pos(); g = self.screen_geo(); shown = QRect(self.shown_pos(), self.size())
        if self._hidden:
            edge = (pos.y() >= g.bottom() - 1) if self.dock_mode() == "bottom" else (pos.y() <= g.top() + 1)
            if edge and shown.left() - 20 <= pos.x() <= shown.right() + 20:
                self._hidden = False; self._leave = 0; self.slide(self.shown_pos())
        else:
            keep = (self._busy or self._drag is not None or self.start.isVisible()
                    or (hasattr(self, "weather_popup") and self.weather_popup.isVisible())
                    or (hasattr(self, "calendar_popup") and self.calendar_popup.isVisible())
                    or (hasattr(self, "folder_popup") and self.folder_popup.isVisible())
                    or any(w is not None and w.isVisible() for w in (self.timer_popup, self.calc_popup, self.sys_popup))
                    or QApplication.activePopupWidget() is not None
                    or shown.adjusted(-10, -10, 10, 10).contains(pos))
            if keep: self._leave = 0
            else:
                self._leave += 120
                if self._leave >= 700:
                    self._hidden = True; self.slide(self.hidden_pos())

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self.cfg.get("locked"):
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is None: return
        np = e.globalPosition().toPoint() - self._drag
        if self.dock_mode() != "none":
            ey = self.shown_pos().y()
            if abs(np.y() - ey) > 48: self.pcfg["dock"] = "none"; self.pcfg["autohide"] = False
            else: np.setY(ey)
        self.move(np)

    def mouseReleaseEvent(self, e):
        if self._drag is None: return
        self._drag = None
        if not self.fixed_screen:
            sc = QApplication.screenAt(self.frameGeometry().center())
            if sc is not None: self._screen = sc
        g = self.screen_geo(); pc = self.pcfg
        if self.dock_mode() == "none":
            if abs(self.y() - g.top()) <= SNAP_DISTANCE: pc["dock"] = "top"
            elif abs(self.y() + self.height() - (g.bottom() + 1)) <= SNAP_DISTANCE: pc["dock"] = "bottom"
        pc["x"], pc["y"] = self.x(), self.y(); self.save_cfg()
        self.place()

    # ---- içerik ----
    def tick(self):
        n = datetime.now(); self.clock.setText(n.strftime("%H:%M") + "\n" + short_date(n))

    def refresh_battery(self):
        was = self.battery.isVisible(); self.battery.refresh()
        if was != self.battery.isVisible(): QTimer.singleShot(50, self.place)

    def load_usage(self):
        while self.meters.count():
            w = self.meters.takeAt(0).widget()
            if w: w.deleteLater()
        try:
            if "w:meters" in self.cfg.get("hidden", []): raise ValueError   # sayaçlar kapalı
            with open(USAGE_FILE, encoding="utf-8") as f:
                for name, rows in json.load(f).items(): self.meters.addWidget(UsageMeter(name, rows))
        except Exception: pass
        self.sep_m.setVisible(self.meters.count() > 0)
        QTimer.singleShot(50, self.place)

    def reset_window_sizes(self):
        self.cfg.pop("start_size", None); self.cfg.pop("folder_size", None); self.save_cfg()
        self.start.resize(560, 660); self.folder_popup.resize(500, 440)

    def open_quick(self):
        if self.quick_panel.isVisible(): self.quick_panel.close(); return
        if time.time() - self.quick_panel.last_hidden < 0.3: return     # aynı tıklamayla kapanıp açılmasın
        self.quick_panel.open_at(self.frameGeometry())

    def open_settings(self):
        if self.settings_panel.isVisible(): self.settings_panel.close(); return
        self.settings_panel.open_at(self.frameGeometry())

    def apply_visibility(self):
        h = set(self.cfg.get("hidden", []))
        np_on = "w:nowplaying" not in h
        self.nowplaying.setVisible(np_on); self.sep_np.setVisible(np_on)
        self.battery.user_hidden = "w:battery" in h; self.refresh_battery()
        self.sysmon.setVisible("w:sysmon" not in h)
        self.wbtn.setVisible("w:weather" not in h)
        self.clock.setVisible("w:clock" not in h)
        self.load_usage()
        QTimer.singleShot(30, self.place)

    def set_weather(self, text, code):
        self.wtext.setText(text)
        self.wicon.kind = "sun" if code <= 1 else "cloud" if code < 51 else "rain"; self.wicon.update()

    @property
    def fx_radius(self):
        return px(18)

    def fx_flat(self):
        mode = self.dock_mode()
        return mode if mode in ("top", "bottom") else None

    def paintEvent(self, _):
        paint_panel(self, px(18), self.fx_flat(), popup=False)

    # ---- menüler ----
    def item_menu(self, btn, gpos):
        m = QMenu(self)
        if btn.custom:
            path = btn.custom.get("path", "")
            if btn.custom.get("kind") == "dir" or os.path.isdir(path):
                act(m, tr("Dosya Gezgini'nde aç"), lambda p=path: open_path(p))
                m.addSeparator()
            act(m, tr("Adını değiştir…"), lambda: self.rename_custom(btn.custom))
            act(m, tr("Kaldır"), lambda: self.remove_custom(btn.item_id))
        else:
            if btn.item_id == "shot":
                act(m, tr("Bölge seç (panoya kopyalanır)"), self.take_region)
                act(m, tr("Bu ekranın görüntüsünü kaydet"), self.save_screen)
                act(m, tr("Ekran görüntüleri klasörünü aç"), lambda: (os.makedirs(shots.shots_dir(), exist_ok=True), open_path(shots.shots_dir())))
                m.addSeparator()
            elif btn.item_id == "timer" and self.timer_popup is not None and self.timer_popup.model.active():
                act(m, tr("Zamanlayıcıyı durdur ve sıfırla"), lambda: self.shell.timer_reset())
                m.addSeparator()
            act(m, tr("Gizle"), lambda: self.hide_item(btn.item_id))
        self.exec_menu(m, gpos)

    def contextMenuEvent(self, e):
        m = QMenu(self); mode = self.dock_mode()
        act(m, tr("Çubuk ayarları… (simgeleri aç/kapat)"), self.open_settings)
        act(m, tr("Görünüm ve tema… (renk, ölçek, ekranlar)"), self.open_appearance)
        m.addSeparator()
        sub = m.addMenu(tr("Yerleşim"))
        act(sub, tr("Serbest (yüzen)"),            lambda v: self.set_dock("none"),   checkable=True, checked=mode == "none")
        act(sub, tr("Ekranın üstüne yapıştır"),    lambda v: self.set_dock("top"),    checkable=True, checked=mode == "top")
        act(sub, tr("Ekranın altına yapıştır"),    lambda v: self.set_dock("bottom"), checkable=True, checked=mode == "bottom")
        if len(QApplication.screens()) > 1:
            act(m, tr("Her ekranda ayrı çubuk"), self.shell.set_multi_monitor, checkable=True, checked=bool(self.cfg.get("multi_monitor")))
        act(m, tr("Otomatik gizle"), self.set_autohide, checkable=True, checked=bool(self.pcfg.get("autohide")))
        rs = act(m, tr("Çalışma alanını ayır (pencereler çubuğun altına girmesin)"), self.set_reserve,
                 checkable=True, checked=bool(self.pcfg.get("reserve", False)))
        rs.setEnabled(mode in ("top", "bottom") and not self.pcfg.get("autohide"))
        m.addSeparator()
        act(m, tr("Klasör ekle…"), self.add_folder)
        act(m, tr("Dosya / uygulama ekle…"), self.add_file)
        m.addSeparator()
        if self.cfg.get("hidden"):
            act(m, tr("Gizli ikonları geri getir"), lambda: (self.cfg.pop("hidden", None), self.save_cfg(), self.shell.rebuild()))
        act(m, tr("İkon sırasını sıfırla"), lambda: (self.cfg.pop("order", None), self.save_cfg(), self.shell.rebuild()))
        act(m, tr("Yenile"), lambda: (self.load_usage(), self.shell.fetch_weather(), self.refresh_battery()))
        act(m, tr("Pencere boyutlarını sıfırla (Başlat / klasör)"), self.reset_window_sizes)
        act(m, tr("Konumu sıfırla (ortala)"), lambda: (self.place(True), self.save_cfg()))
        act(m, tr("Konumu ve sıralamayı kilitle"), lambda v: (self.cfg.__setitem__("locked", v), self.save_cfg()),
            checkable=True, checked=bool(self.cfg.get("locked")))
        m.addSeparator()
        up = m.addMenu(tr("Güncelleme (sürüm {0})").format(__version__))
        act(up, tr("Şimdi denetle"), lambda: self.updater.check(manual=True))
        act(up, tr("Otomatik denetle (günde bir)"), self.updater.set_auto, checkable=True, checked=bool(self.cfg.get("update_auto", True)))
        act(up, tr("Güncelleme kaynağı…"), self.updater.ask_source)
        bk = m.addMenu(tr("Ayarları taşı"))
        act(bk, tr("Dışa aktar…"), self.shell.export_settings_dialog)
        act(bk, tr("İçe aktar…"), self.shell.import_settings_dialog)
        act(m, tr("Windows ile başlat"), _set_autostart, checkable=True, checked=autostart_enabled())
        m.addSeparator()
        act(m, tr("Çıkış"), QApplication.quit)
        self.exec_menu(m, e.globalPos())
