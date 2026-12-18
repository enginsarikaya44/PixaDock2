"""Basit hesap makinesi paneli: tuş takımı + klavyeden yazma, canlı önizleme, son işlemler, sonuca tıklayınca kopyalama."""
from PyQt6.QtCore import QEvent, QTimer, Qt
from PyQt6.QtWidgets import QApplication, QGridLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from .calc import calculate
from .panelbase import AnchoredPanel, title_label
from .theme import ss
from .i18n import lang, tr

ERRORS = {"div_zero": tr("Sıfıra bölünemez"), "syntax": tr("Geçersiz ifade"), "too_big": tr("Sayı çok büyük"),
          "domain": tr("Tanımsız"), "too_long": tr("İfade çok uzun"), "empty": ""}

KEY_STYLE = """
QPushButton { background: rgba(255,255,255,22); border: none; border-radius: 12px; color: #ffffff; font-size: 17px; font-weight: 600; }
QPushButton:hover { background: rgba(255,255,255,42); }
QPushButton:pressed { background: rgba(255,255,255,60); }
QPushButton#op { background: rgba(255,255,255,34); color: #7cc2ff; font-size: 19px; }
QPushButton#fn { background: rgba(255,255,255,14); color: #aab6c4; font-size: 15px; }
QPushButton#eq { background: #2f86e0; color: #fffffe; font-size: 20px; }
QPushButton#eq:hover { background: #4da3ff; }
"""

OPS = "+−×÷"


class CalcPopup(AnchoredPanel):
    def __init__(self, shell):
        super().__init__(shell, 300)
        self.history = []; self.just_evaluated = False
        dec = "." if lang() == "en" else ","
        v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 16); v.setSpacing(8)
        v.addWidget(title_label(tr("Hesap makinesi")))
        self.hist = QLabel(""); self.hist.setAlignment(Qt.AlignmentFlag.AlignRight); self.hist.setWordWrap(True)
        ss(self.hist, "font-size:11px; color:#8fa0b5;"); v.addWidget(self.hist)
        self.edit = QLineEdit(); self.edit.setAlignment(Qt.AlignmentFlag.AlignRight); self.edit.setPlaceholderText("0")
        ss(self.edit, "QLineEdit { background: transparent; border: none; color: #ffffff; font-size: 28px; font-weight: 700; padding: 0; }")
        self.edit.textChanged.connect(self._preview); self.edit.returnPressed.connect(self.evaluate)
        self.edit.installEventFilter(self); v.addWidget(self.edit)
        self.result = QPushButton(""); self.result.setCursor(Qt.CursorShape.PointingHandCursor)
        self.result.setToolTip(tr("Sonucu kopyala")); self.result.clicked.connect(lambda _=False: self._copy())
        ss(self.result, "QPushButton { background: transparent; border: none; color: #aab6c4; font-size: 14px; text-align: right; padding: 0; }"
                        "QPushButton:hover { color: #ffffff; }")
        v.addWidget(self.result)

        grid = QGridLayout(); grid.setSpacing(6)
        keys = [("C", "fn"), ("⌫", "fn"), ("%", "fn"), ("÷", "op"),
                ("7", ""), ("8", ""), ("9", ""), ("×", "op"),
                ("4", ""), ("5", ""), ("6", ""), ("−", "op"),
                ("1", ""), ("2", ""), ("3", ""), ("+", "op"),
                ("( )", "fn"), ("0", ""), (dec, ""), ("=", "eq")]
        for i, (k, kind) in enumerate(keys):
            b = QPushButton(k); b.setFixedHeight(46); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if kind: b.setObjectName(kind)
            ss(b, KEY_STYLE); b.clicked.connect(lambda _=False, k=k: self.press(k))
            grid.addWidget(b, i // 4, i % 4)
        v.addLayout(grid)

    # ---- tuşlar ----
    def press(self, k):
        t = self.edit.text()
        if k == "C": self.edit.clear(); self.result.setText(""); self.just_evaluated = False
        elif k == "⌫": self.just_evaluated = False; self.edit.backspace()
        elif k == "=": self.evaluate()
        elif k == "( )":
            opens = t.count("(") - t.count(")")
            self._insert("(" if opens <= 0 or (t and t[-1] in OPS + "(") or not t else ")")
        else:
            if self.just_evaluated and k not in OPS + "%":            # sonuçtan sonra rakam: yeni işlem
                self.edit.clear()
            self._insert(k)
        self.edit.setFocus()

    def _insert(self, s):
        self.just_evaluated = False; self.edit.insert(s)

    def _preview(self, _text=None):
        if self.just_evaluated: return
        res, err = calculate(self.edit.text())
        self.result.setText(("= " + res) if res is not None and res != self.edit.text().strip() else
                            (ERRORS.get(err, "") if err not in ("syntax", "empty") else ""))

    def evaluate(self):
        expr = self.edit.text().strip()
        res, err = calculate(expr)
        if res is None:
            self.result.setText(ERRORS.get(err, "") or tr("Geçersiz ifade")); return
        self.history = (self.history + [f"{expr} = {res}"])[-3:]
        self.hist.setText("\n".join(self.history))
        self.edit.setText(res); self.result.setText(tr("Kopyalamak için tıkla")); self.just_evaluated = True
        QTimer.singleShot(0, self.place)

    def _copy(self):
        text = self.edit.text().strip()
        if not text: return
        res, _e = calculate(text)
        QApplication.clipboard().setText(res if res is not None else text)
        self.result.setText(tr("Kopyalandı: {0}").format(res if res is not None else text))

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == QEvent.Type.KeyPress:
            if e.key() == Qt.Key.Key_Equal: self.evaluate(); return True
            if e.key() == Qt.Key.Key_Escape: self.close(); return True
            if e.key() == Qt.Key.Key_Delete and not self.edit.hasSelectedText() and self.edit.cursorPosition() == len(self.edit.text()):
                self.press("C"); return True
            if self.just_evaluated and e.text() and e.text() not in "+-*/×÷−^%" and e.text().isprintable():
                self.edit.clear(); self.just_evaluated = False
            elif e.text(): self.just_evaluated = False
        return super().eventFilter(obj, e)

    def after_open(self):
        self.edit.setFocus(); self.edit.selectAll()
