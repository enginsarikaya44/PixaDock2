"""Başlat menüsü: uygulama listesi, sabitlenmişler, arama, güç menüsü."""
import ctypes
import json
import os
import subprocess
import time
from PyQt6.QtCore import (QEvent, QMimeData, QPoint, QRectF, QSize, Qt, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import (QApplication, QFileIconProvider, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QToolButton, QVBoxLayout, QWidget)
from .config import DEFAULT_PINS
from .icons import icon_for
from .qtbase import QMenu
from .resizing import ResizeMixin
from .widgets import (IconButton, act)
from .shortcuts import entry_for_path
from .winapi import (launch_target, open_path, run)
from .theme import (pal, ss)
from .themefx import (ThemeFx, paint_panel)
from .i18n import tr


# ----------------------------- BAŞLAT MENÜSÜ -----------------------------
START_STYLE = """
QLineEdit { background: rgba(255,255,255,20); border: 1px solid rgba(255,255,255,40); border-radius: 20px;
            padding: 0 16px; color: #ffffff; font-size: 13px; selection-background-color: #2f86e0; }
QLineEdit:focus { border: 1px solid rgba(120,190,255,210); }
QLabel { color: #eef2f7; }
QListWidget { background: transparent; border: none; outline: none; color: #eef2f7; font-size: 13px; }
QListWidget::item { padding: 6px 8px; border-radius: 8px; }
QListWidget::item:hover { background: rgba(255,255,255,28); }
QListWidget::item:selected { background: rgba(255,255,255,42); color: #ffffff; }
QToolButton { background: transparent; border: none; border-radius: 10px; color: #eef2f7; font-size: 11px; }
QToolButton:hover { background: rgba(255,255,255,30); }
QPushButton { background: transparent; border: none; }
QPushButton:hover { background: transparent; border: none; }
QPushButton:pressed { background: transparent; border: none; }
QPushButton::menu-indicator { width: 0; height: 0; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,70); border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

PIN_MIME = "application/x-startpin"

class AppList(QListWidget):
    """Tüm uygulamalar listesi: öğeler sabitlenmişler alanına sürüklenebilir."""
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setDragEnabled(True); self.setDefaultDropAction(Qt.DropAction.CopyAction)

    def mimeData(self, items):
        m = QMimeData()
        if items:
            m.setData(PIN_MIME, json.dumps(items[0].data(Qt.ItemDataRole.UserRole), ensure_ascii=False).encode("utf-8"))
        return m

    def startDrag(self, actions):
        self.owner._dragging = True
        try: super().startDrag(actions)
        finally: self.owner._dragging = False

class PinButton(QToolButton):
    def __init__(self, entry, icon, on_click, on_menu):
        super().__init__()
        nm = entry["name"]
        self.setIcon(icon); self.setIconSize(QSize(36, 36))
        self.setText(nm if len(nm) <= 11 else nm[:10] + "…"); self.setToolTip(nm)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setFixedSize(84, 76); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(lambda _=False: on_click(entry))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pt: on_menu(entry, self.mapToGlobal(pt)))

class StartMenu(ThemeFx, ResizeMixin, QWidget):
    fx_radius = 20
    apps_ready = pyqtSignal(object)

    def __init__(self, bar):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.NoDropShadowWindowHint)
        self.bar = bar; self.last_hidden = 0.0; self.entries = []
        self.prov = QFileIconProvider()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        ss(self, START_STYLE)
        self.setMinimumSize(420, 460); self.setMaximumSize(1200, 1100)
        sz = bar.cfg.get("start_size")
        self.resize(*(sz if (isinstance(sz, list) and len(sz) == 2) else (560, 660)))
        self._rs_init()
        self._drop_overlay = False
        self.keep_open = False; self._dragging = False
        if os.name == "nt":
            try:
                val = ctypes.c_int(1)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 2, ctypes.byref(val), ctypes.sizeof(val))
            except Exception:
                pass

        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 14); v.setSpacing(10)
        self.search = QLineEdit(); self.search.setPlaceholderText(tr("Uygulama ara…")); self.search.setFixedHeight(40); self.search.setAcceptDrops(False)
        self.search.textChanged.connect(self.filter); self.search.returnPressed.connect(self.launch_first)
        v.addWidget(self.search)

        self.pin_title = QLabel(tr("Sabitlenmiş")); ss(self.pin_title, "font-size:13px; font-weight:700;")
        v.addWidget(self.pin_title)
        self.grid_host = QWidget(); self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(2)
        v.addWidget(self.grid_host)

        self.all_title = QLabel(tr("Tüm uygulamalar")); ss(self.all_title, "font-size:13px; font-weight:700; margin-top:4px;")
        v.addWidget(self.all_title)
        self.list = AppList(self); self.list.setIconSize(QSize(26, 26))
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.itemClicked.connect(lambda it: self.launch(it.data(Qt.ItemDataRole.UserRole)))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.list_menu)
        v.addWidget(self.list, 1)

        bottom = QHBoxLayout(); bottom.setContentsMargins(4, 6, 4, 0)
        user = os.environ.get("USERNAME", tr("Kullanıcı"))
        av = QLabel(user[:1].upper()); av.setFixedSize(32, 32); av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ss(av, "background:#2f86e0; border-radius:16px; font-weight:700; font-size:14px; color:#fff;")
        nm = QLabel(user); ss(nm, "font-size:13px; font-weight:600;")
        pw = IconButton("power", tr("Güç"), size=38, icon=22); pw.clicked.connect(lambda _=False: self.power_menu(pw))
        self.pin_btn = IconButton("pin", "", size=38, icon=20); self.pin_btn.clicked.connect(lambda _=False: self.toggle_keep())
        self._sync_pin_btn()
        bottom.addWidget(av); bottom.addWidget(nm); bottom.addStretch(1); bottom.addWidget(self.pin_btn); bottom.addWidget(pw)
        v.addLayout(bottom)

        self.apps_ready.connect(self.set_apps)
        self.refresh_pins()

    # ---- uygulama listesi (arka planda toplanır) ----
    def scan(self):
        entries = {}
        dirs = [os.path.join(os.environ.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs"),
                os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")]
        bad = ("uninstall", "kaldır", "remove ")
        for base in dirs:
            for root_, _d, files in os.walk(base):
                for f in files:
                    if f.lower().endswith(".lnk"):
                        name = f[:-4]; low = name.lower()
                        if any(w in low for w in bad): continue
                        path = os.path.join(root_, f)
                        entries.setdefault(low, {"name": name, "launch": path, "icon": path})
        self.apps_ready.emit(sorted(entries.values(), key=lambda d: d["name"].lower()))
        try:  # Mağaza uygulamaları (Ayarlar, Hesap Makinesi vb.)
            cmd = ["powershell", "-NoProfile", "-Command",
                   "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"]
            out = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, text=True, timeout=30, encoding="utf-8", errors="replace",
                                 creationflags=0x08000000 if os.name == "nt" else 0)
            data = json.loads(out.stdout or "[]")
            if isinstance(data, dict): data = [data]
            for a in data:
                name, aid = a.get("Name"), a.get("AppID")
                if not name or not aid or any(w in name.lower() for w in bad): continue
                low = name.lower()
                if low in entries: entries[low]["aumid"] = aid       # lnk kaydına AUMID (paketli uygulama ikonu için)
                else: entries[low] = {"name": name, "launch": "shell:AppsFolder\\" + aid, "icon": None, "aumid": aid}
            self.apps_ready.emit(sorted(entries.values(), key=lambda d: d["name"].lower()))
        except Exception:
            pass

    def set_apps(self, entries):
        self.entries = entries; self.list.clear()
        for e in entries:
            it = QListWidgetItem(icon_for(e, self.prov), e["name"])
            it.setData(Qt.ItemDataRole.UserRole, e); self.list.addItem(it)
        self.filter(self.search.text())

    # ---- sabitlenmişler ----
    def pins(self):
        if "pinned" not in self.bar.cfg: return [dict(p) for p in DEFAULT_PINS]
        return self.bar.cfg["pinned"]

    def set_pins(self, pins):
        self.bar.cfg["pinned"] = pins; self.bar.save_cfg(); self.refresh_pins()

    def pin_cols(self):
        return max(3, (self.width() - 44) // 84)

    def refresh_pins(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w: w.hide(); w.deleteLater()
        cols = self.pin_cols(); self._cols = cols
        for i, e in enumerate(self.pins()[:min(18, cols * 3)]):     # en fazla 3 satır göster
            self.grid.addWidget(PinButton(e, icon_for(e, self.prov), self.launch, self.pin_menu), i // cols, i % cols)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "grid") and self.pin_cols() != getattr(self, "_cols", None): self.refresh_pins()

    def pin_menu(self, entry, gpos):
        m = QMenu(self)
        act(m, tr("Sabitlemeyi kaldır"), lambda: self.set_pins([p for p in self.pins() if p["name"] != entry["name"]]))
        m.exec(gpos)

    def list_menu(self, pt):
        it = self.list.itemAt(pt)
        if not it: return
        e = it.data(Qt.ItemDataRole.UserRole); pins = self.pins(); m = QMenu(self)
        if any(p["name"] == e["name"] for p in pins):
            act(m, tr("Sabitlemeyi kaldır"), lambda: self.set_pins([p for p in pins if p["name"] != e["name"]]))
        else:
            act(m, tr("Başlangıca sabitle"), lambda: self.set_pins(pins + [{"name": e["name"], "launch": e["launch"], "icon": e.get("icon"), "aumid": e.get("aumid")}]))
        m.exec(self.list.mapToGlobal(pt))

    # ---- arama / açma ----
    def filter(self, text):
        t = text.strip().lower(); searching = bool(t)
        self.pin_title.setVisible(not searching); self.grid_host.setVisible(not searching)
        self.all_title.setText(tr("Sonuçlar") if searching else tr("Tüm uygulamalar"))
        first = -1
        for i in range(self.list.count()):
            it = self.list.item(i); hide = t not in it.text().lower(); it.setHidden(hide)
            if not hide and first < 0: first = i
        if searching and first >= 0: self.list.setCurrentRow(first)

    def launch_first(self):
        for i in range(self.list.count()):
            if not self.list.item(i).isHidden():
                self.launch(self.list.item(i).data(Qt.ItemDataRole.UserRole)); return

    def launch(self, entry):
        self.close(); launch_target(entry["launch"], entry.get("args", ""), entry.get("cwd", ""))

    def power_menu(self, btn):
        m = QMenu(self)
        act(m, tr("Uyku"), lambda: (self.close(), run("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")))
        act(m, tr("Kilitle"), lambda: (self.close(), run("rundll32.exe user32.dll,LockWorkStation")))
        m.addSeparator()
        act(m, tr("Oturumu kapat"), lambda: self.confirm(tr("Oturum kapatılsın mı?"), "shutdown /l"))
        act(m, tr("Yeniden başlat"), lambda: self.confirm(tr("Bilgisayar yeniden başlatılsın mı?"), "shutdown /r /t 0"))
        act(m, tr("Kapat||güç"), lambda: self.confirm(tr("Bilgisayar kapatılsın mı?"), "shutdown /s /t 0"))
        sz = m.sizeHint()
        m.exec(btn.mapToGlobal(QPoint(btn.width() - sz.width(), -sz.height() - 4)))

    def confirm(self, text, cmd):
        self.close()
        with self.bar.busy():
            r = QMessageBox.question(None, tr("Onay"), text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if r == QMessageBox.StandardButton.Yes: run(cmd)

    def open_at(self, cx, bar_rect, keep=False):
        g = self.bar.screen_geo(bar_rect); w, h = self.width(), self.height()
        x = max(g.left() + 8, min(cx - w // 2, g.right() - w - 8))
        y = bar_rect.top() - h - 10 if bar_rect.center().y() > g.center().y() else bar_rect.bottom() + 10
        y = max(g.top() + 8, min(y, g.bottom() - h - 8))
        self.search.clear(); self.list.scrollToTop(); self.refresh_pins()
        self.keep_open = keep; self._sync_pin_btn()
        self.move(x, y); self.show(); self.raise_(); self.activateWindow(); self.search.setFocus()

    def hideEvent(self, e):
        self._rs_stop(); self.last_hidden = time.time(); super().hideEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            if (not self.bar._busy and not QApplication.activePopupWidget()
                    and not self.keep_open and not self._dragging):
                self.close()
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape: self.close()
        else: super().keyPressEvent(e)

    def toggle_keep(self):
        self.keep_open = not self.keep_open; self._sync_pin_btn()

    def _sync_pin_btn(self):
        self.pin_btn.kind = "pin_on" if self.keep_open else "pin"
        self.pin_btn.setToolTip(tr("Açık tutuluyor (kapatmak için tıkla)") if self.keep_open
                                else tr("Açık tut: Gezgin/masaüstünden dosya sürükleyip bırakabilmek için"))
        self.pin_btn.update()

    def pin_paths(self, paths):
        pins = self.pins(); added = 0
        for path in paths:
            entry = entry_for_path(path)          # .lnk ise gerçek hedefe çevrilir
            if any(p.get("launch") == entry["launch"] and p.get("args", "") == entry.get("args", "") for p in pins): continue
            pins.append(entry); added += 1
        if added: self.set_pins(pins)

    # ---- sürükle-bırak ile başlat menüsüne kısayol ekleme ----
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasFormat(PIN_MIME):
            e.acceptProposedAction()
            self._drop_overlay = True; self.update()
        else:
            e.ignore()

    def dragMoveEvent(self, e): e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._drop_overlay = False; self.update()

    def dropEvent(self, e):
        self._drop_overlay = False; self.update()
        pins = self.pins()
        added = 0
        md = e.mimeData()
        if md.hasFormat(PIN_MIME):          # "Tüm uygulamalar" listesinden sürüklendi
            try: ent = json.loads(bytes(md.data(PIN_MIME)).decode("utf-8"))
            except Exception: ent = None
            if ent and ent.get("launch") and not any(p.get("launch") == ent["launch"] or p.get("name") == ent.get("name") for p in pins):
                pins.append({k: v for k, v in ent.items() if k in ("name", "launch", "icon", "kind", "aumid", "args", "cwd", "icon_loc", "icon_index")})
                self.set_pins(pins)
            e.setDropAction(Qt.DropAction.CopyAction); e.accept(); return
        for u in e.mimeData().urls():
            if not u.isLocalFile(): continue
            entry = entry_for_path(u.toLocalFile())      # .lnk ise gerçek hedefe çevrilir (kısayol silinse de çalışır)
            if any(p.get("launch") == entry["launch"] and p.get("args", "") == entry.get("args", "") for p in pins): continue
            pins.append(entry)
            added += 1
        if added:
            self.set_pins(pins)
        e.acceptProposedAction()

    def paintEvent(self, _):
        p = paint_panel(self, 20)
        # sürükleme sırasında kılavuz çerçevesi
        if self._drop_overlay:
            p.setPen(QPen(QColor(*pal()['focus'], 200), 2.5, Qt.PenStyle.DashLine))
            p.setBrush(QBrush(QColor(*pal()['focus'], 28)))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(4, 4, -4, -4), 17, 17)
            p.setPen(QColor(pal()['link']))
            f = QFont("Segoe UI"); f.setPixelSize(14); p.setFont(f)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Sabitlere eklemek için bırakın"))
