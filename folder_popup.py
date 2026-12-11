"""Klasör kısayolu içeriği penceresi."""
import os
import subprocess
import time
from PyQt6.QtCore import (QEvent, QRectF, Qt)
from PyQt6.QtGui import (QBrush, QColor, QFontMetrics, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget)
from .icons import kind_icon
from .icons_win import get_file_icon
from .qtbase import QMenu
from .resizing import ResizeMixin
from .startmenu import (PinButton, START_STYLE)
from .widgets import (IconButton, act)
from .winapi import open_path
from .theme import ss
from .themefx import (ThemeFx, paint_panel)
from .i18n import tr


# ----------------------------- KLASÖR POPUP -----------------------------
class FolderPopup(ThemeFx, ResizeMixin, QWidget):
    size_key = "folder_size"

    def __init__(self, bar):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.NoDropShadowWindowHint)
        self.bar = bar
        self.root_path = ""
        self.cur_path = ""
        self.history = []
        self.items_data = []   # [(name, full_path, is_dir, icon)]
        self.last_hidden = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        ss(self, START_STYLE + """
            QScrollArea { background: transparent; border: none; }
        """)
        self.setMinimumSize(340, 320); self.setMaximumSize(1100, 1000)
        sz = bar.cfg.get("folder_size")
        self.resize(*(sz if (isinstance(sz, list) and len(sz) == 2) else (500, 440)))
        self._rs_init()

        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(10)

        # Üst başlık çubuğu: [Geri] [Klasör Adı / Yol] [Gezginde Aç]
        top = QHBoxLayout()
        top.setSpacing(8)
        self.back_btn = IconButton("back", tr("Üst / önceki klasöre dön"), size=32, icon=18)
        self.back_btn.clicked.connect(self.go_back)
        self.back_btn.setVisible(False)
        top.addWidget(self.back_btn)

        tbox = QVBoxLayout()
        tbox.setSpacing(1)
        self.title_lbl = QLabel(tr("Klasör"))
        ss(self.title_lbl, "font-size: 14px; font-weight: 800; color: #ffffff;")
        self.path_lbl = QLabel("")
        ss(self.path_lbl, "font-size: 10px; color: #8fa0b5;")
        tbox.addWidget(self.title_lbl)
        tbox.addWidget(self.path_lbl)
        top.addLayout(tbox, 1)

        self.count_lbl = QLabel("")
        ss(self.count_lbl, "font-size: 11px; color: #7cc2ff; font-weight: 600;")
        top.addWidget(self.count_lbl)

        self.exp_btn = IconButton("folder", tr("Dosya Gezgini'nde aç"), size=34, icon=20)
        self.exp_btn.clicked.connect(self.open_in_explorer)
        top.addWidget(self.exp_btn)
        v.addLayout(top)

        # Arama kutusu
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Klasör içinde ara…"))
        self.search.setFixedHeight(34)
        self.search.textChanged.connect(self.render_items)
        self.search.returnPressed.connect(self.activate_first)
        v.addWidget(self.search)

        # İçerik alanı (Kaydırılabilir ızgara)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_host = QWidget()
        ss(self.grid_host, "background: transparent;")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(2, 2, 2, 2)
        self.grid.setSpacing(4)
        self.scroll.setWidget(self.grid_host)
        v.addWidget(self.scroll, 1)

        self.empty_lbl = QLabel(tr("Bu klasör boş"))
        self.empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ss(self.empty_lbl, "font-size: 12px; color: #8fa0b5; padding: 24px;")
        self.empty_lbl.setVisible(False)
        v.addWidget(self.empty_lbl)

    def open_folder(self, path, title, target_rect, bar_rect):
        path = os.path.normpath(path)
        if not os.path.isdir(path):
            open_path(path); return
        self.root_path = path
        self.history = []
        self._load_dir(path, title)

        g = self.bar.screen_geo(bar_rect); w, h = self.width(), self.height()
        cx = target_rect.center().x()
        x = max(g.left() + 8, min(cx - w // 2, g.right() - w - 8))
        y = bar_rect.top() - h - 10 if bar_rect.center().y() > g.center().y() else bar_rect.bottom() + 10
        y = max(g.top() + 8, min(y, g.bottom() - h - 8))
        self.move(x, y); self.show(); self.raise_(); self.activateWindow()
        self.search.setFocus()

    def _load_dir(self, path, custom_title=None):
        self.cur_path = path
        name = custom_title or os.path.basename(path.rstrip("\\/")) or path
        self.title_lbl.setText(name)
        fm = QFontMetrics(self.path_lbl.font())
        self.path_lbl.setText(fm.elidedText(path, Qt.TextElideMode.ElideMiddle, max(200, self.width() - 150)))
        self.path_lbl.setToolTip(path)
        self.back_btn.setVisible(len(self.history) > 0)

        self.items_data = []
        try:
            with os.scandir(path) as it:
                entries = list(it)
        except Exception:
            entries = []

        # Önce klasörler, sonra dosyalar (alfabetik, gizli sistem dosyalarını atla)
        dirs, files = [], []
        for e in entries:
            if e.name.startswith(".") or e.name.lower() in ("desktop.ini", "thumbs.db"):
                continue
            try:
                if os.name == "nt" and (e.stat().st_file_attributes & 0x02):  # FILE_ATTRIBUTE_HIDDEN
                    continue
            except Exception:
                pass
            try:
                is_d = e.is_dir()
            except Exception:
                is_d = False
            (dirs if is_d else files).append((e.name, e.path, is_d))

        dirs.sort(key=lambda x: x[0].lower())
        files.sort(key=lambda x: x[0].lower())

        for nm, fp, is_d in (dirs + files):
            disp = nm[:-4] if nm.lower().endswith(".lnk") else nm
            ic = get_file_icon(fp)
            if ic is None or ic.isNull():
                ic = kind_icon("folder" if is_d else "file")
            self.items_data.append((disp, fp, is_d, ic))

        self.count_lbl.setText(tr("{0} öğe").format(len(self.items_data)))
        self.search.blockSignals(True); self.search.clear(); self.search.blockSignals(False)
        self.render_items()

    def render_items(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w: w.hide(); w.deleteLater()

        q = self.search.text().strip().lower()
        filtered = [it for it in self.items_data if q in it[0].lower()] if q else self.items_data

        self.empty_lbl.setText(tr("Eşleşen öğe bulunamadı") if q else tr("Bu klasör boş"))
        self.empty_lbl.setVisible(len(filtered) == 0)
        self.scroll.setVisible(len(filtered) > 0)

        cols = self.folder_cols(); self._cols = cols
        for i, (disp, fp, is_d, ic) in enumerate(filtered):
            entry = {"name": disp, "path": fp, "is_dir": is_d}
            btn = PinButton(entry, ic, self.on_item_click, self.on_item_menu)
            btn.setToolTip(f"{disp}\n{fp}")
            self.grid.addWidget(btn, i // cols, i % cols)
        self.grid.setRowStretch((len(filtered) // cols) + 1, 1)
        self.scroll.verticalScrollBar().setValue(0)

    def folder_cols(self):
        return max(3, (self.width() - 36 - 16) // 88)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "grid") and hasattr(self, "items_data") and self.folder_cols() != getattr(self, "_cols", None):
            self.render_items()

    def on_item_click(self, entry):
        fp = entry["path"]
        if entry["is_dir"]:
            self.history.append(self.cur_path)
            self._load_dir(fp)
        else:
            self.close()
            open_path(fp)

    def on_item_menu(self, entry, gpos):
        fp = entry["path"]
        m = QMenu(self)
        if entry["is_dir"]:
            act(m, tr("Popup içinde aç"), lambda: self.on_item_click(entry))
            act(m, tr("Dosya Gezgini'nde aç"), lambda: (self.close(), open_path(fp)))
        else:
            act(m, tr("Aç"), lambda: (self.close(), open_path(fp)))
            act(m, tr("Dosya konumunu aç"), lambda: (self.close(), subprocess.Popen(["explorer.exe", f"/select,{fp}"])))
        m.addSeparator()
        act(m, tr("Yolu kopyala"), lambda: QApplication.clipboard().setText(fp))
        m.exec(gpos)

    def activate_first(self):
        q = self.search.text().strip().lower()
        filtered = [it for it in self.items_data if q in it[0].lower()] if q else self.items_data
        if filtered:
            disp, fp, is_d, _ic = filtered[0]
            self.on_item_click({"name": disp, "path": fp, "is_dir": is_d})

    def go_back(self):
        if self.history:
            prev = self.history.pop()
            self._load_dir(prev)

    def open_in_explorer(self):
        p = self.cur_path
        self.close()
        open_path(p)

    def hideEvent(self, e):
        self._rs_stop(); self.last_hidden = time.time(); super().hideEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            if not self.bar._busy and not QApplication.activePopupWidget():
                self.close()
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
        elif e.key() == Qt.Key.Key_Backspace and not self.search.text() and self.history:
            self.go_back()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        paint_panel(self, 18)
