"""Ayarları dışa/içe aktarma (Qt'siz): ayarlar, kısayol kopyaları ve kullanım sayaçları tek bir .zip paketinde.

Yeni bilgisayara taşırken yollar değişebileceği için kullanıcı/AppData/kısayol klasörü yolları pakette
{USERPROFILE}, {APPDATA}, {SHORTCUTS} belirteçleriyle saklanır ve içe aktarırken bu bilgisayarın yollarıyla doldurulur.
İçe aktarma güvenilmez girdi sayılır: zip içindeki yollar, boyutlar ve her ayarın türü doğrulanır; mevcut ayarların
yedeği içe aktarmadan önce otomatik alınır.
"""
import copy
import json
import os
import re
import time
import zipfile

from .config import DATA_DIR, USAGE_FILE
from .shortcuts import SHORTCUT_DIR
from .timers import normalize_pomodoro
from .theme_core import normalize_scale, normalize_theme
from .version import __version__
from .i18n import tr

APP_ID = "PixaDock"
LEGACY_APP_IDS = ("TaskbarDock",)          # eski adla dışa aktarılmış paketler de içe aktarılabilir
FORMAT = 1
MAX_TOTAL = 50 * 1024 * 1024          # paketin açılmış toplam boyut sınırı
MAX_FILE = 8 * 1024 * 1024
MAX_FILES = 2000
KEEP_BACKUPS = 10
# Başka bilgisayara taşınabilen ayarlar. Pencere konumları (x, y, bars) bilgisayara/monitöre özgüdür, dışarıda bırakılır.
EXPORT_KEYS = ("custom", "order", "hidden", "pinned", "theme", "scale", "multi_monitor", "weather_loc",
               "update_source", "update_auto", "start_size", "folder_size", "locked", "dock", "autohide", "reserve", "language",
               "anim", "fs_hide", "game_mode", "timer_sound", "pomodoro")


class BackupError(Exception):
    """Kullanıcıya olduğu gibi gösterilebilecek (Türkçe) yedekleme hatası."""


# ----------------------------------------------------------------------------- yol belirteçleri
def default_tokens(store_dir=None):
    toks = []
    for name, path in (("SHORTCUTS", store_dir or SHORTCUT_DIR), ("APPDATA", os.environ.get("APPDATA") or ""),
                       ("USERPROFILE", os.path.expanduser("~"))):
        if path and path != "~": toks.append((name, os.path.normpath(path)))
    return sorted(toks, key=lambda t: len(t[1]), reverse=True)           # en uzun yol önce (SHORTCUTS, APPDATA'nın içindedir)


def _under(s, base):
    n = len(base)
    if len(s) < n or os.path.normcase(s[:n]) != os.path.normcase(base): return False
    return len(s) == n or s[n] in ("\\", "/")


def _walk(obj, fn):
    if isinstance(obj, dict): return {k: _walk(v, fn) for k, v in obj.items()}
    if isinstance(obj, list): return [_walk(v, fn) for v in obj]
    if isinstance(obj, str): return fn(obj)
    return obj


def tokenize(obj, tokens):
    def f(s):
        for name, base in tokens:
            if _under(s, base): return "{" + name + "}" + s[len(base):]
        return s
    return _walk(obj, f)


def detokenize(obj, tokens):
    table = dict(tokens)
    def f(s):
        m = re.match(r"\{(SHORTCUTS|APPDATA|USERPROFILE)\}(.*)$", s, re.S)
        if not m or m.group(1) not in table: return s
        rest = m.group(2).replace("\\", os.sep).replace("/", os.sep)
        return table[m.group(1)] + rest
    return _walk(obj, f)


# ----------------------------------------------------------------------------- doğrulama
def _str(v, n=400):
    return v if isinstance(v, str) and len(v) <= n else None


def _int(v, lo, hi):
    try: return max(lo, min(hi, int(v)))
    except (TypeError, ValueError): return None


def _clean_item(it, used):
    if not isinstance(it, dict): return None
    name, path = _str(it.get("name"), 200), _str(it.get("path"), 1000)
    if not name or not path: return None
    iid = _str(it.get("id"), 60)
    if not iid or not iid.startswith("custom:") or iid in used: iid = "custom:" + os.urandom(4).hex()
    used.add(iid)
    out = {"id": iid, "name": name, "path": path, "kind": "dir" if it.get("kind") == "dir" else "file"}
    for k in ("args", "cwd", "icon_path"):
        if _str(it.get(k), 1000): out[k] = it[k]
    if "icon_index" in it and _int(it["icon_index"], -100000, 100000) is not None: out["icon_index"] = _int(it["icon_index"], -100000, 100000)
    return out


def _clean_pin(p):
    if not isinstance(p, dict): return None
    name, launch = _str(p.get("name"), 200), _str(p.get("launch"), 1000)
    if not name or not launch: return None
    out = {"name": name, "launch": launch}
    for k in ("icon", "kind", "aumid", "args", "cwd", "icon_loc"):
        if _str(p.get(k), 1000): out[k] = p[k]
    if "icon_index" in p and _int(p["icon_index"], -100000, 100000) is not None: out["icon_index"] = _int(p["icon_index"], -100000, 100000)
    return out


def _clean_size(v):
    if isinstance(v, (list, tuple)) and len(v) == 2:
        w, h = _int(v[0], 300, 3000), _int(v[1], 300, 3000)
        if w and h: return [w, h]
    return None


def _clean_loc(v):
    if not isinstance(v, dict): return None
    try: lat, lon = float(v["lat"]), float(v["lon"])
    except (KeyError, TypeError, ValueError): return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180): return None
    return {"name": _str(v.get("name"), 120) or "Konum", "lat": lat, "lon": lon}


def _clean_source(v):
    s = _str(v, 300)
    if s is None: return None
    s = s.strip()
    return s if (s == "" or re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", s) or s.startswith("https://")) else None


def sanitize(settings):
    """İçe aktarılan ayarları doğrular/temizler. Dönen: (temiz_ayarlar, atlanan_anahtarlar)."""
    clean, skipped = {}, []
    for k in EXPORT_KEYS:
        if k not in settings: continue
        v, out = settings[k], None
        if k == "custom":
            used = set()
            out = [c for c in (_clean_item(i, used) for i in (v if isinstance(v, list) else [])) if c]
        elif k == "pinned":
            out = [c for c in (_clean_pin(i) for i in (v if isinstance(v, list) else [])) if c][:40]
        elif k == "hidden":
            out = [s for s in (v if isinstance(v, list) else []) if _str(s, 80)]
        elif k == "order":
            out = {g: [s for s in lst if _str(s, 80)] for g, lst in (v.items() if isinstance(v, dict) else []) if g in ("apps", "ctrl") and isinstance(lst, list)}
        elif k == "theme": out = normalize_theme(v)
        elif k == "scale": out = normalize_scale(v)
        elif k in ("multi_monitor", "update_auto", "locked", "autohide", "reserve", "anim", "fs_hide", "game_mode", "timer_sound"): out = bool(v)
        elif k == "pomodoro": out = normalize_pomodoro(v) if isinstance(v, dict) else None
        elif k == "dock": out = v if v in ("none", "top", "bottom") else None
        elif k == "language": out = v if v in ("tr", "en") else None
        elif k == "weather_loc": out = _clean_loc(v)
        elif k in ("start_size", "folder_size"): out = _clean_size(v)
        elif k == "update_source": out = _clean_source(v)
        if out is None: skipped.append(k)
        else: clean[k] = out
    return clean, skipped


def _safe_member(name):
    """Zip girdisi güvenli bir göreli yol mu? (mutlak yol, '..', sürücü harfi, ters eğik çizgi yok)"""
    if not name or name.startswith("/") or "\\" in name or ":" in name or "\0" in name: return False
    return ".." not in name.split("/")


def _open_bundle(path):
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise BackupError(tr("Bu dosya geçerli bir PixaDock ayar paketi (.zip) değil."))
    try:
        infos = z.infolist()
        if len(infos) > MAX_FILES: raise BackupError(tr("Paket beklenenden çok fazla dosya içeriyor."))
        if sum(i.file_size for i in infos) > MAX_TOTAL: raise BackupError(tr("Paket beklenenden çok büyük."))
        for i in infos:
            if not _safe_member(i.filename): raise BackupError(tr("Paket güvenli olmayan bir dosya yolu içeriyor; içe aktarma durduruldu."))
        try:
            info = z.getinfo("manifest.json")
            if info.file_size > MAX_FILE: raise BackupError(tr("Paket bildirimi (manifest) çok büyük."))
            manifest = json.loads(z.read(info).decode("utf-8"))
        except KeyError:
            raise BackupError(tr("Pakette manifest.json yok; bu bir PixaDock ayar paketi değil."))
        except (ValueError, UnicodeDecodeError):
            raise BackupError(tr("Paket bildirimi (manifest.json) okunamadı."))
        if not isinstance(manifest, dict) or manifest.get("app") not in (APP_ID,) + LEGACY_APP_IDS: raise BackupError(tr("Bu paket PixaDock'a ait değil."))
        if not isinstance(manifest.get("format"), int) or manifest["format"] > FORMAT:
            raise BackupError(tr("Bu paket programın daha yeni bir sürümüyle oluşturulmuş; önce programı güncelle."))
        if not isinstance(manifest.get("settings"), dict): raise BackupError(tr("Paketteki ayarlar okunamadı."))
        return z, manifest
    except Exception:
        z.close(); raise


# ----------------------------------------------------------------------------- dışa aktarma
def export_settings(cfg, dest, usage_file=None, store_dir=None, tokens=None):
    usage_file = usage_file or USAGE_FILE; store_dir = store_dir or SHORTCUT_DIR
    toks = tokens if tokens is not None else default_tokens(store_dir)
    settings = tokenize({k: copy.deepcopy(cfg[k]) for k in EXPORT_KEYS if k in cfg}, toks)
    manifest = {"app": APP_ID, "format": FORMAT, "version": __version__, "exported": time.strftime("%Y-%m-%d %H:%M:%S"), "settings": settings}
    n_short = 0
    has_usage = os.path.isfile(usage_file) and os.path.getsize(usage_file) <= MAX_FILE
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        if has_usage: z.write(usage_file, "usage.json")
        if os.path.isdir(store_dir):
            for root, _d, files in os.walk(store_dir):
                for f in files:
                    full = os.path.join(root, f)
                    if os.path.getsize(full) > MAX_FILE: continue
                    z.write(full, "shortcuts/" + os.path.relpath(full, store_dir).replace(os.sep, "/")); n_short += 1
    return {"settings": len(settings), "shortcuts": n_short, "usage": has_usage}


# ----------------------------------------------------------------------------- içe aktarma
def backup_current(cfg, data_dir=None, now=None):
    """Mevcut ayarların yedeğini DATA_DIR/backups altına yazar (son KEEP_BACKUPS adet saklanır). Yolu döner."""
    d = os.path.join(data_dir or DATA_DIR, "backups"); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "taskbar_config-" + time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + ".json")
    n = 1
    while os.path.exists(path):
        path = path[:-5].split("#")[0] + f"#{n}.json"; n += 1
    with open(path, "w", encoding="utf-8") as f: json.dump(cfg, f, ensure_ascii=False, indent=1)
    olds = sorted(x for x in os.listdir(d) if x.startswith("taskbar_config-") and x.endswith(".json"))
    for old in olds[:-KEEP_BACKUPS]:
        try: os.remove(os.path.join(d, old))
        except OSError: pass
    return path


def _needs_check(v):
    return isinstance(v, str) and ("\\" in v or "/" in v) and not v.lower().startswith(("shell:", "ms-settings:", "http://", "https://", "microsoft."))


def import_settings(path, current_cfg, usage_file=None, store_dir=None, data_dir=None, tokens=None, now=None):
    """Paketi içe aktarır. Dönen: (yeni_ayarlar, rapor). Hata olursa BackupError (hiçbir şey değişmez)."""
    usage_file = usage_file or USAGE_FILE; store_dir = store_dir or SHORTCUT_DIR
    toks = tokens if tokens is not None else default_tokens(store_dir)
    z, manifest = _open_bundle(path)
    with z:
        clean, skipped = sanitize(detokenize(manifest["settings"], toks))
        backup = backup_current(current_cfg, data_dir, now)
        restored, has_usage = 0, False
        for info in z.infolist():
            if info.is_dir() or info.file_size > MAX_FILE: continue
            if info.filename.startswith("shortcuts/") and len(info.filename) > len("shortcuts/"):
                dest = os.path.join(store_dir, *info.filename[len("shortcuts/"):].split("/"))
                if os.path.commonpath([os.path.abspath(dest), os.path.abspath(store_dir)]) != os.path.abspath(store_dir): continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "wb") as f: f.write(z.read(info))
                restored += 1
            elif info.filename == "usage.json":
                os.makedirs(os.path.dirname(os.path.abspath(usage_file)), exist_ok=True)
                with open(usage_file, "wb") as f: f.write(z.read(info))
                has_usage = True
    new_cfg = {k: v for k, v in current_cfg.items() if k not in EXPORT_KEYS}      # konum gibi dışa aktarılmayanlar korunur
    new_cfg.update(clean)                                                          # pakette olmayan dışa aktarılabilir anahtarlar silinir
    missing = [c["name"] for c in clean.get("custom", []) if _needs_check(c["path"]) and not os.path.exists(c["path"])]
    missing += [p["name"] for p in clean.get("pinned", []) if _needs_check(p["launch"]) and not os.path.exists(p["launch"])]
    return new_cfg, {"backup": backup, "settings": len(clean), "skipped": skipped, "shortcuts": restored, "usage": has_usage,
                     "missing": missing, "exported": manifest.get("exported", ""), "version": manifest.get("version", "")}
