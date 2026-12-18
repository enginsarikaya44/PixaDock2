"""Zamanlayıcı paneli: geri sayım, Pomodoro ve kronometre; süre dolunca sesli uyarı."""
import os
from datetime import datetime, timedelta

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                             QProgressBar, QSpinBox, QVBoxLayout, QWidget)

from .panelbase import AnchoredPanel, button, section_label, title_label
from .theme import ss
from .timers import PRESETS, TimerModel, parse_minutes
from .i18n import tr

PHASE_NAMES = {"work": tr("Çalışma"), "short": tr("Kısa mola"), "long": tr("Uzun mola")}


def play_alert(times=1):
    """Windows'un uyarı sesini (sessiz değilse) birkaç kez çalar; Windows dışında sistem bip sesi."""
    def once():
        try:
            if os.name == "nt":
                import winsound
                winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS | winsound.SND_ASYNC); return
        except Exception:
            pass
        QApplication.beep()
    for i in range(max(1, times)): QTimer.singleShot(i * 1300, once)


class TimerPopup(AnchoredPanel):
    def __init__(self, shell):
        super().__init__(shell, 340)
        self.model = TimerModel(pomodoro=shell.cfg.get("pomodoro"))
        last = shell.cfg.get("timer_last")
        if isinstance(last, int) and 0 < last <= 24 * 3600: self.model.set_duration(last)
        v = QVBoxLayout(self); v.setContentsMargins(20, 16, 20, 14); v.setSpacing(10)
        v.addWidget(title_label(tr("Zamanlayıcı")))

        seg = QHBoxLayout(); seg.setSpacing(6); self.mode_group = QButtonGroup(self); self.mode_btns = {}
        for key, text in (("countdown", tr("Geri sayım")), ("pomodoro", "Pomodoro"), ("stopwatch", tr("Kronometre"))):
            b = button(text, "seg", lambda k=key: self._set_mode(k), checkable=True)
            self.mode_group.addButton(b); self.mode_btns[key] = b; seg.addWidget(b)
        seg.addStretch(1); v.addLayout(seg)

        self.big = QLabel("5:00"); self.big.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ss(self.big, "font-size:46px; font-weight:800; color:#ffffff;")
        self.sub = QLabel(""); self.sub.setAlignment(Qt.AlignmentFlag.AlignCenter); ss(self.sub, "font-size:12px; color:#aab6c4;")
        self.prog = QProgressBar(); self.prog.setRange(0, 1000); self.prog.setTextVisible(False); self.prog.setFixedHeight(4)
        v.addWidget(self.big); v.addWidget(self.sub); v.addWidget(self.prog)

        # geri sayım: hazır süreler + özel süre
        self.cd_box = QWidget(); cl = QVBoxLayout(self.cd_box); cl.setContentsMargins(0, 0, 0, 0); cl.setSpacing(6)
        grid = QGridLayout(); grid.setHorizontalSpacing(6); grid.setVerticalSpacing(6)
        for i, m in enumerate(PRESETS):
            grid.addWidget(button(tr("{0} dk").format(m), "act", lambda m=m: self._preset(m * 60)), i // 4, i % 4)
        cl.addLayout(grid)
        self.custom = QLineEdit(); self.custom.setPlaceholderText(tr("Özel süre (dakika ya da dk:sn) — Enter"))
        self.custom.returnPressed.connect(self._custom); cl.addWidget(self.custom)
        v.addWidget(self.cd_box)

        # Pomodoro ayarları
        self.po_box = QWidget(); pl = QVBoxLayout(self.po_box); pl.setContentsMargins(0, 0, 0, 0); pl.setSpacing(4)
        pl.addWidget(section_label(tr("POMODORO (DAKİKA)")))
        prow = QHBoxLayout(); prow.setSpacing(6); self.spins = {}
        for key, text, lo, hi in (("work", tr("Çalışma"), 1, 180), ("short", tr("Kısa mola"), 1, 60),
                                  ("long", tr("Uzun mola"), 1, 120), ("rounds", tr("Tur"), 1, 12)):
            col = QVBoxLayout(); col.setSpacing(2); lab = QLabel(text); ss(lab, "font-size:10px; color:#aab6c4;")
            sp = QSpinBox(); sp.setRange(lo, hi); sp.setValue(self.model.pomo[key]); sp.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sp.valueChanged.connect(lambda _v: self._pomo_changed()); self.spins[key] = sp
            col.addWidget(lab); col.addWidget(sp); prow.addLayout(col)
        pl.addLayout(prow); v.addWidget(self.po_box)

        ctl = QHBoxLayout(); ctl.setSpacing(8)
        self.b_start = button(tr("Başlat"), "primary", self._toggle)
        self.b_reset = button(tr("Sıfırla"), "act", self._reset)
        self.b_skip = button(tr("Atla"), "act", self._skip); self.b_skip.setToolTip(tr("Sıradaki aşamaya geç"))
        ctl.addWidget(self.b_start, 1); ctl.addWidget(self.b_reset); ctl.addWidget(self.b_skip); v.addLayout(ctl)

        self.sound = QCheckBox(tr("Süre dolunca sesli uyar")); self.sound.setChecked(bool(shell.cfg.get("timer_sound", True)))
        self.sound.toggled.connect(lambda on: shell.set_option("timer_sound", on)); v.addWidget(self.sound)

        self._alert_style = None
        self.sync()

    # ---- durum ----
    def _set_mode(self, mode):
        self.model.set_mode(mode); self.sync(); self.bar.timer_changed(); QTimer.singleShot(0, self.place)

    def _preset(self, seconds):
        self.model.set_duration(seconds); self.bar.cfg["timer_last"] = int(seconds); self.bar.save_cfg()
        self.model.start(); self.sync(); self.bar.timer_changed()

    def _custom(self):
        secs = parse_minutes(self.custom.text())
        if secs is None:
            self.custom.selectAll(); self.sub.setText(tr("Geçersiz süre. Örnek: 12, 1,5 ya da 2:30")); return
        self.custom.clear(); self._preset(secs)

    def _pomo_changed(self):
        d = {k: sp.value() for k, sp in self.spins.items()}
        self.model.set_pomodoro(d); self.bar.cfg["pomodoro"] = self.model.pomo; self.bar.save_cfg(); self.sync()

    def _toggle(self):
        if self.model.finished: self.model.dismiss()                 # "Tamam": uyarıyı kapat, süre yeniden hazır
        else: self.model.toggle()
        self.sync(); self.bar.timer_changed()

    def _reset(self):
        if self.model.mode == "pomodoro" and not self.model.active(): self.model.reset_pomodoro()
        else: self.model.reset()
        self.sync(); self.bar.timer_changed()

    def _skip(self):
        self.model.skip_phase(); self.sync(); self.bar.timer_changed()

    def tick(self):
        """Shell'in zamanlayıcısından (çalışırken 4 kez/sn) çağrılır."""
        ev = self.model.tick()
        if ev == "done":
            if self.bar.cfg.get("timer_sound", True): play_alert(3)
            self.bar.timer_alert()
        elif ev == "phase":
            if self.bar.cfg.get("timer_sound", True): play_alert(1)
        if self.isVisible(): self.sync()
        return ev

    def sync(self):
        m = self.model
        for k, b in self.mode_btns.items():
            b.blockSignals(True); b.setChecked(k == m.mode); b.blockSignals(False)
        self.cd_box.setVisible(m.mode == "countdown"); self.po_box.setVisible(m.mode == "pomodoro")
        self.b_skip.setVisible(m.mode == "pomodoro")
        self.big.setText(m.display())
        if m.finished: self.sub.setText(tr("Süre doldu!"))
        elif m.mode == "pomodoro":
            self.sub.setText(tr("{0} • Tur {1}/{2}").format(PHASE_NAMES[m.phase], m.round, m.pomo["rounds"]))
        elif m.mode == "stopwatch": self.sub.setText(tr("Kronometre"))
        elif m.running:
            self.sub.setText(tr("Bitiş: {0}").format((datetime.now() + timedelta(seconds=m.remaining())).strftime("%H:%M")))
        else: self.sub.setText(tr("Duraklatıldı") if m.active() else "")
        pr = m.progress(); self.prog.setVisible(pr is not None); self.prog.setValue(int((pr or 0) * 1000))
        self.b_start.setText(tr("Tamam") if m.finished else tr("Duraklat") if m.running else
                             tr("Devam et") if m.active() else tr("Başlat"))
        if self._alert_style != m.finished:
            self._alert_style = m.finished
            ss(self.big, "font-size:46px; font-weight:800; color:%s;" % ("#ff8a8f" if m.finished else "#ffffff"))

    def before_open(self): self.sync()
