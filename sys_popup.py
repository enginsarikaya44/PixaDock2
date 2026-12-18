"""Sistem göstergesi ayrıntı penceresi: işlemci, bellek ve ağ için son 60 saniyenin grafikleri."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .panelbase import AnchoredPanel, button, title_label
from .sysmon import fmt_gb, fmt_rate, level_color
from .theme import ss
from .widgets import Sparkline
from .winapi import run
from .i18n import pct as pct_text, tr

DOWN_COLOR, UP_COLOR = "#4da3ff", "#ffb02e"


class _Card(QWidget):
    def __init__(self, title, peak):
        super().__init__()
        self.setObjectName("card"); self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        ss(self, "QWidget#card { background: rgba(255,255,255,14); border-radius: 12px; }")
        v = QVBoxLayout(self); v.setContentsMargins(12, 10, 12, 10); v.setSpacing(6)
        row = QHBoxLayout(); row.setSpacing(6)
        t = QLabel(title); ss(t, "font-size:11px; font-weight:700; color:#aab6c4;")
        self.value = QLabel("--"); self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        ss(self.value, "font-size:16px; font-weight:800; color:#ffffff;")
        row.addWidget(t); row.addStretch(1); row.addWidget(self.value); v.addLayout(row)
        self.detail = QLabel(""); ss(self.detail, "font-size:10px; color:#8fa0b5;"); v.addWidget(self.detail)
        self.spark = Sparkline(peak); v.addWidget(self.spark)


class SysPopup(AnchoredPanel):
    def __init__(self, shell):
        super().__init__(shell, 360)
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(10)
        head = QHBoxLayout(); head.addWidget(title_label(tr("Sistem"))); head.addStretch(1)
        head.addWidget(button(tr("Görev Yöneticisi"), "link", lambda: (self.close(), run("taskmgr.exe")))); v.addLayout(head)
        self.cpu = _Card(tr("İŞLEMCİ"), 100.0); self.mem = _Card(tr("BELLEK"), 100.0); self.net = _Card(tr("AĞ"), None)
        for c in (self.cpu, self.mem, self.net): v.addWidget(c)
        legend = QLabel(f"<span style='color:{DOWN_COLOR}'>■</span> {tr('İndirme')}   <span style='color:{UP_COLOR}'>■</span> {tr('Yükleme')}")
        ss(legend, "font-size:10px; color:#8fa0b5;"); self.net.layout().addWidget(legend)
        hint = QLabel(tr("Son 60 saniye, saniyede bir güncellenir.")); ss(hint, "font-size:10px; color:#8fa0b5;"); v.addWidget(hint)

    def on_data(self, d, hist):
        if not self.isVisible(): return
        cpu, mem = d.get("cpu"), d.get("mem")
        self.cpu.value.setText(pct_text(int(round(cpu))) if cpu is not None else "--")
        self.cpu.spark.set_series([(hist["cpu"], level_color(cpu or 0))])
        self.mem.value.setText(pct_text(int(mem)) if mem is not None else "--")
        if d.get("mem_total"): self.mem.detail.setText(tr("{0} / {1} kullanımda").format(fmt_gb(d["mem_used"]), fmt_gb(d["mem_total"])))
        self.mem.spark.set_series([(hist["mem"], level_color(mem or 0))])
        self.net.value.setText(f"↓ {fmt_rate(d.get('down', 0))}")
        self.net.detail.setText(tr("Yükleme: {0}").format(fmt_rate(d.get("up", 0))))
        self.net.spark.set_series([(hist["down"], DOWN_COLOR), (hist["up"], UP_COLOR)])
