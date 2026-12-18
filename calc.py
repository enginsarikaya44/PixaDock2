"""Basit hesap makinesi (Qt'siz): güvenli ifade değerlendirme ve sonuç biçimlendirme.

`eval` kullanılmaz; ifade ast ile ayrıştırılıp yalnızca sayılar, + − × ÷ ^ %, parantez ve birkaç fonksiyon çalıştırılır.
Ondalık ayırıcı olarak hem virgül hem nokta kabul edilir; sonuç seçili dile göre yazılır (Türkçe: 3,14).
"""
import ast
import math
import operator
import re

from .i18n import lang


class CalcError(ValueError):
    pass


_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
_UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"sqrt": math.sqrt, "kök": math.sqrt, "sin": lambda x: math.sin(math.radians(x)), "cos": lambda x: math.cos(math.radians(x)),
          "tan": lambda x: math.tan(math.radians(x)), "log": math.log10, "ln": math.log, "abs": abs}
_CONSTS = {"pi": math.pi, "π": math.pi, "e": math.e}
MAX_LEN = 200
MAX_POW = 1000


def normalize(expr):
    """Görsel işaretleri Python sözdizimine çevirir; ondalık virgülü noktaya, '%' işaretini /100'e çevirir."""
    s = (expr or "").strip()
    s = re.sub(r"√\s*(\d+(?:[.,]\d+)?)", r"sqrt(\1)", s)          # √16 → sqrt(16); √(…) aşağıda sqrt(…) olur
    for a, b in (("×", "*"), ("x", "*"), ("X", "*"), ("÷", "/"), (":", "/"), ("−", "-"), ("–", "-"), ("^", "**"),
                 ("√", "sqrt"), ("π", "pi")):
        s = s.replace(a, b)
    s = s.replace(",", ".")
    s = s.replace("%", "/100")
    return s


def _ev(n):
    if isinstance(n, ast.Expression): return _ev(n.body)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool): return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
        a, b = _ev(n.left), _ev(n.right)
        if isinstance(n.op, ast.Pow) and abs(b) > MAX_POW: raise CalcError("too_big")
        if isinstance(n.op, ast.Div) and b == 0: raise CalcError("div_zero")
        return _BIN[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and type(n.op) in _UN: return _UN[type(n.op)](_ev(n.operand))
    if isinstance(n, ast.Name) and n.id in _CONSTS: return _CONSTS[n.id]
    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and len(n.args) == 1
            and not n.keywords):
        try: return _FUNCS[n.func.id](_ev(n.args[0]))
        except (ValueError, OverflowError): raise CalcError("domain")
    raise CalcError("syntax")


def evaluate(expr):
    """İfadenin değeri (float/int). Hatalı ifadede CalcError."""
    s = normalize(expr)
    if not s: raise CalcError("empty")
    if len(s) > MAX_LEN: raise CalcError("too_long")
    try: tree = ast.parse(s, mode="eval")
    except SyntaxError: raise CalcError("syntax")
    try: v = _ev(tree)
    except (OverflowError, ZeroDivisionError): raise CalcError("too_big")
    if isinstance(v, complex) or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))): raise CalcError("domain")
    return v


def fmt_number(v, language=None):
    """Sonucu okunur yazar: gereksiz sıfırlar atılır, en fazla 10 anlamlı basamak; Türkçede ondalık virgül."""
    code = language or lang()
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15: v = int(v)
    if isinstance(v, int):
        text = str(v) if abs(v) < 10 ** 15 else f"{v:.6e}"
    else:
        text = f"{v:.10g}"
        if "e" in text:
            mant, ex = text.split("e"); text = f"{mant}e{int(ex)}"
    if code != "en": text = text.replace(".", ",")
    return text


def calculate(expr, language=None):
    """(sonuç metni, None) ya da (None, hata kodu)."""
    try: return fmt_number(evaluate(expr), language), None
    except CalcError as e: return None, str(e)
