"""Sabitler, varsayılan simgeler ve ayar/veri dosyası yolları (.exe iken AppData)."""
from .i18n import tr


# ------------------------- AYARLAR -------------------------
LAT, LON = 38.35, 38.31            # hava durumu konumu (Malatya)

BOTTOM_MARGIN = 10                 # serbest modda ilk açılışta ekran altından boşluk

SNAP_DISTANCE = 24                 # kenara yapışma mesafesi (px)

HIDDEN_STRIP = 3                   # gizliyken ekranda kalan şerit (px)

LAUNCHERS = [                      # (ikon türü, ipucu, komut)   "win" = Başlat menüsünü açar
    ("win",      tr("Başlat"),        ""),
    ("gear",     tr("Ayarlar"),       "start ms-settings:"),
    ("browser",  tr("Tarayıcı"),      "start https://www.google.com"),
    ("terminal", "Terminal",      "wt.exe"),
    ("folder",   tr("Dosyalar"),      "explorer.exe"),
    ("download", tr("İndirilenler"),  "explorer.exe shell:Downloads"),
    ("bin",      tr("Geri Dönüşüm"),  "explorer.exe shell:RecycleBinFolder"),
]

DEFAULT_PINS = [                   # Başlat menüsünde ilk sabitlenmiş uygulamalar
    {"name": tr("Dosya Gezgini"),   "launch": "explorer.exe",           "kind": "folder"},
    {"name": tr("Ayarlar"),         "launch": "ms-settings:",           "kind": "gear"},
    {"name": "Terminal",        "launch": "wt.exe",                 "kind": "terminal"},
    {"name": tr("Tarayıcı"),        "launch": "https://www.google.com", "kind": "browser"},
    {"name": tr("Hesap Makinesi"),  "launch": "calc.exe"},
    {"name": tr("Not Defteri"),     "launch": "notepad.exe"},
    {"name": "Paint",           "launch": "mspaint.exe"},
    {"name": tr("Görev Yöneticisi"), "launch": "taskmgr.exe"},
]

from .paths import CONFIG_FILE, DATA_DIR, FROZEN, HERE, USAGE_FILE   # noqa: F401 (geri uyumluluk için buradan da alınır)

# Güncelleme kaynağı: "kullanici/depo" (GitHub Releases) ya da https://.../latest.json. Boşsa kullanıcı menüden ayarlar.
UPDATE_SOURCE = ""
