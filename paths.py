"""Program/veri klasörü yolları ve eski adlı (Taskbar Dock) kurulumdan taşıma. Qt'siz, arayüz metni içermez.

.exe olarak kurulunca program klasörü (Program Files) yazılamayabilir: ayarlar/günlükler kullanıcının AppData klasöründe
tutulur. Program eskiden "TaskbarDock" adıyla çalıştığı için ilk açılışta o klasörün bir kopyası yeni ada alınır;
eski klasör silinmez (geri dönüş için yedek olarak kalır).
"""
import json
import os
import shutil
import sys

APP_DIR_NAME = "PixaDock"
LEGACY_DIR_NAME = "TaskbarDock"
CONFIG_NAME = "pixadock_config.json"
LEGACY_CONFIG_NAME = "taskbar_config.json"

FROZEN = getattr(sys, "frozen", False)          # PyInstaller ile .exe yapıldıysa True
HERE = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _replace_prefix(obj, old, new):
    """Ayar içindeki eski klasör yollarını yenisine çevirir (büyük/küçük harf duyarsız, yalnızca klasör sınırında)."""
    if isinstance(obj, dict): return {k: _replace_prefix(v, old, new) for k, v in obj.items()}
    if isinstance(obj, list): return [_replace_prefix(v, old, new) for v in obj]
    if isinstance(obj, str) and len(obj) >= len(old) and os.path.normcase(obj[:len(old)]) == os.path.normcase(old) \
            and (len(obj) == len(old) or obj[len(old)] in ("\\", "/")):
        return new + obj[len(old):]
    return obj


def migrate_data_dir(new_dir, old_dir):
    """Eski veri klasörü varsa ve yenisi henüz yoksa kopyalar, ayarlardaki eski yolları yeniye çevirir. Taşındıysa True."""
    if not old_dir or not os.path.isdir(old_dir) or os.path.exists(new_dir): return False
    try:
        shutil.copytree(old_dir, new_dir)
    except Exception:
        shutil.rmtree(new_dir, ignore_errors=True); return False
    old_cfg, new_cfg = os.path.join(new_dir, LEGACY_CONFIG_NAME), os.path.join(new_dir, CONFIG_NAME)
    if os.path.isfile(old_cfg) and not os.path.exists(new_cfg):
        try:
            with open(old_cfg, encoding="utf-8") as f: cfg = json.load(f)
            with open(new_cfg, "w", encoding="utf-8") as f:
                json.dump(_replace_prefix(cfg, os.path.normpath(old_dir), os.path.normpath(new_dir)), f, ensure_ascii=False, indent=1)
        except Exception:
            pass
    return True


def migrate_config_name(data_dir):
    """Kaynak koddan çalışırken ayar dosyasının eski adı (taskbar_config.json) varsa yeni ada kopyalar."""
    old, new = os.path.join(data_dir, LEGACY_CONFIG_NAME), os.path.join(data_dir, CONFIG_NAME)
    if os.path.isfile(old) and not os.path.exists(new):
        try: shutil.copy2(old, new)
        except OSError: pass


_appdata = os.environ.get("APPDATA") or HERE
if FROZEN:
    DATA_DIR = os.path.join(_appdata, APP_DIR_NAME)
    migrate_data_dir(DATA_DIR, os.path.join(_appdata, LEGACY_DIR_NAME))
else:
    DATA_DIR = HERE
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    DATA_DIR = HERE
migrate_config_name(DATA_DIR)

USAGE_FILE = os.path.join(DATA_DIR, "usage.json")
CONFIG_FILE = os.path.join(DATA_DIR, CONFIG_NAME)
