"""Takvim penceresi."""
from PyQt6.QtCore import (QDate, QEvent, QLocale, QRectF, QSize, QTimer, Qt)
from PyQt6.QtGui import (QBrush, QColor, QIcon, QLinearGradient, QPainter, QPalette, QPen, QTextCharFormat)
from PyQt6.QtWidgets import (QCalendarWidget, QFrame, QLabel, QTableView, QToolButton, QVBoxLayout, QWidget)
from datetime import datetime
from .theme import (asset, pal, ss)
from .themefx import (ThemeFx, paint_panel)
from .i18n import lang, tr


CAL_STYLE = """
QCalendarWidget { background: transparent; }
QCalendarWidget QWidget#qt_calendar_navigationbar {
    background: rgba(255, 255, 255, 22);
    border-radius: 8px;
    min-height: 32px;
}
QCalendarWidget QToolButton {
    color: #ffffff;
    font-size: 12px;
    font-weight: 700;
    icon-size: 16px;
    background: transparent;
    border-radius: 6px;
    padding: 3px 6px;
}
QCalendarWidget QToolButton:hover {
    background: rgba(255, 255, 255, 35);
}
QCalendarWidget QMenu {
    background: #1d222b;
    color: #ffffff;
    border: 1px solid rgba(255,255,255,40);
    border-radius: 6px;
}
QCalendarWidget QSpinBox {
    background: rgba(255, 255, 255, 25);
    color: #ffffff;
    border-radius: 4px;
    selection-background-color: #2f86e0;
}
QCalendarWidget QTableView {
    background: transparent;
    selection-background-color: #2f86e0;
    selection-color: #ffffff;
    color: #eef2f7;
    outline: none;
    alternate-background-color: transparent;
}
QCalendarWidget QTableView::item:hover {
    background: rgba(255, 255, 255, 30);
    border-radius: 6px;
}
QCalendarWidget QTableView::item:selected {
    background: #2f86e0;
    color: #ffffff;
    border-radius: 6px;
    font-weight: bold;
}
QCalendarWidget QHeaderView::section {
    background: transparent;
    color: #8fa0b5;
    font-weight: 700;
    font-size: 11px;
    border: none;
    padding: 3px 0;
}
"""

MONTH_NAMES_TR = ["", tr("Ocak"), tr("Şubat"), tr("Mart"), tr("Nisan"), tr("Mayıs"), tr("Haziran"),
                  tr("Temmuz"), tr("Ağustos"), tr("Eylül"), tr("Ekim"), tr("Kasım"), tr("Aralık")]

DAY_NAMES_TR = [tr("Pazartesi"), tr("Salı"), tr("Çarşamba"), tr("Perşembe"), tr("Cuma"), tr("Cumartesi"), tr("Pazar")]

class CalendarPopup(ThemeFx, QWidget):
    def __init__(self, bar):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.NoDropShadowWindowHint)
        self.bar = bar
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(320, 360)

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)

        h_box = QVBoxLayout()
        h_box.setSpacing(1)
        self.clock_lbl = QLabel("--:--:--")
        ss(self.clock_lbl, "font-size: 24px; font-weight: 800; color: #ffffff;")
        self.date_lbl = QLabel("")
        ss(self.date_lbl, "font-size: 12px; font-weight: 600; color: #7cc2ff;")
        h_box.addWidget(self.clock_lbl)
        h_box.addWidget(self.date_lbl)
        v.addLayout(h_box)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        ss(line, "background: rgba(255, 255, 255, 35); min-height: 1px; max-height: 1px;")
        v.addWidget(line)

        self.cal = QCalendarWidget()
        ss(self.cal, CAL_STYLE + """
QCalendarWidget QToolButton#qt_calendar_prevmonth { qproperty-icon: url(%LEFT%); icon-size: 16px; min-width: 28px; }
QCalendarWidget QToolButton#qt_calendar_nextmonth { qproperty-icon: url(%RIGHT%); icon-size: 16px; min-width: 28px; }
QCalendarWidget QToolButton#qt_calendar_monthbutton { padding-right: 18px; }
QCalendarWidget QToolButton#qt_calendar_monthbutton::menu-indicator {
    image: url(%DOWN%); subcontrol-origin: padding; subcontrol-position: right center;
    width: 10px; height: 10px; right: 5px; }
""")
        self.cal.setLocale(QLocale(QLocale.Language.English if lang() == "en" else QLocale.Language.Turkish))   # ay/gün adları
        self.cal.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.cal.setGridVisible(False)
        self.apply_cal_theme()
        v.addWidget(self.cal, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.tick()

    def _fix_cal_arrows(self):
        # QCalendarWidget stil değişince kendi ikonlarını sıfırlayabiliyor; her açılışta oklarımızı yeniden ata
        for name, key in (("qt_calendar_prevmonth", "left"), ("qt_calendar_nextmonth", "right")):
            b = self.cal.findChild(QToolButton, name)
            if b is not None:
                b.setArrowType(Qt.ArrowType.NoArrow); b.setIcon(QIcon(asset(key))); b.setIconSize(QSize(16, 16))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)

    def apply_cal_theme(self):
        """Gün/hafta sonu/başlık yazılarını ve takvimin palet renklerini temaya göre açıkça atar.
        QCalendarWidget gün renklerini stil dosyasından değil kendi paletinden alabildiği için açık temada
        okunmaz kalabiliyordu; burada her rol ayrıca belirlenir."""
        t = pal(); light = t["mode"] == "light"
        fg, dim = QColor(t["fg"]), QColor(t["fg3"])
        weekend = QColor("#c4343b" if light else "#ff8a8f")
        clear = QColor(0, 0, 0, 0)
        p = self.cal.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText): p.setColor(group, role, fg)
            for role in (QPalette.ColorRole.Base, QPalette.ColorRole.AlternateBase, QPalette.ColorRole.Window, QPalette.ColorRole.Button): p.setColor(group, role, clear)
            p.setColor(group, QPalette.ColorRole.Highlight, QColor(t["accent"]))
            p.setColor(group, QPalette.ColorRole.HighlightedText, QColor(t["accent_text"]))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):   # önceki/sonraki ayın günleri
            p.setColor(QPalette.ColorGroup.Disabled, role, dim)
        self.cal.setPalette(p)
        view = self.cal.findChild(QTableView)
        if view is not None:
            view.setPalette(p); view.viewport().setAutoFillBackground(False)
        day_fmt = QTextCharFormat(); day_fmt.setForeground(QBrush(fg))
        end_fmt = QTextCharFormat(); end_fmt.setForeground(QBrush(weekend))
        for d in (Qt.DayOfWeek.Monday, Qt.DayOfWeek.Tuesday, Qt.DayOfWeek.Wednesday, Qt.DayOfWeek.Thursday, Qt.DayOfWeek.Friday):
            self.cal.setWeekdayTextFormat(d, day_fmt)
        for d in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday): self.cal.setWeekdayTextFormat(d, end_fmt)
        head = QTextCharFormat(); head.setForeground(QBrush(dim)); head.setFontWeight(700)
        self.cal.setHeaderTextFormat(head)
        self.cal.update()

    def tick(self):
        now = datetime.now()
        self.clock_lbl.setText(now.strftime("%H:%M:%S"))
        mname = MONTH_NAMES_TR[now.month]
        dname = DAY_NAMES_TR[now.weekday()]
        self.date_lbl.setText(f"{now.day} {mname} {now.year}, {dname}")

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
        self.cal.setSelectedDate(QDate.currentDate())
        self.apply_cal_theme()
        self._fix_cal_arrows()
        self.tick()
        self.move(x, y); self.show(); self.activateWindow()

    def paintEvent(self, _):
        paint_panel(self, 18)
