"""Kısayol (.lnk) kayıtları: masaüstü gibi yerlerden gelen kısayolu, kısayol silinse de çalışacak kalıcı bir kayda çevirir.

Çubuğa/Başlat menüsüne bir .lnk eklenince kayıt kısayol dosyasına DEĞİL, kısayolun gerçek hedefine (ör. uygulamanın .exe'si)
bağlanır; kısayoldaki argümanlar, çalışma klasörü ve özel ikon da kayda alınır. Hedef çözülemezse (Mağaza uygulaması gibi)
kısayol dosyasının bir kopyası uygulamanın kendi klasörüne alınır. Qt gerektirmez.
"""
import hashlib
import os
import shutil

from .config import DATA_DIR
from .lnk import parse_lnk

SHORTCUT_DIR = os.path.join(DATA_DIR, "shortcuts")


def _norm(p):
    return os.path.normcase(os.path.normpath(p or "")).lower()


def is_transient_shortcut(path, store_dir=None):
    """Silinebilir/taşınabilir bir .lnk mi? Uygulamanın kendi kopyaları ve Başlat menüsü klasörü (yükleyicilerin
    yönettiği kısayollar) hariç tutulur."""
    if not path or not str(path).lower().endswith(".lnk") or not os.path.isfile(path): return False
    p = _norm(path)
    if _norm(store_dir or SHORTCUT_DIR) in p: return False
    return (os.sep + "start menu" + os.sep) not in p


def _persist_icon(icon_path, store):
    """Tek başına .ico dosyası kısayolla birlikte (masaüstünden) silinebilir: uygulamanın klasörüne kopyala."""
    if icon_path.lower().endswith(".ico") and os.path.isfile(icon_path):
        try:
            d = os.path.join(store, "icons"); os.makedirs(d, exist_ok=True)
            dest = os.path.join(d, hashlib.sha1(_norm(icon_path).encode("utf-8", "replace")).hexdigest()[:12] + ".ico")
            if not os.path.exists(dest): shutil.copy2(icon_path, dest)
            return dest
        except OSError:
            return icon_path
    return icon_path


def _copy_into(path, store):
    try:
        os.makedirs(store, exist_ok=True)
        dest = os.path.join(store, os.path.basename(path))
        if os.path.exists(dest):
            with open(path, "rb") as a, open(dest, "rb") as b:
                if a.read() == b.read(): return dest                      # aynı dosya zaten kopyalanmış
            stem, ext = os.path.splitext(os.path.basename(path))
            dest = os.path.join(store, f"{stem}-{hashlib.sha1(_norm(path).encode('utf-8', 'replace')).hexdigest()[:6]}{ext}")
        shutil.copy2(path, dest)
        return dest
    except OSError:
        return path


def resolve_shortcut(path, store_dir=None):
    """.lnk dosyasını kalıcı bir kayda çevirir; .lnk değilse None.
    Dönen: {'path', 'kind': 'file'|'dir', 'args', 'cwd', 'icon_path'?, 'icon_index'?, 'copied'}"""
    p = os.path.normpath(path or "")
    if not p.lower().endswith(".lnk") or not os.path.isfile(p): return None
    store = store_dir or SHORTCUT_DIR
    info = parse_lnk(p) or {}
    tgt = info.get("target")
    if tgt:
        tgt = os.path.normpath(os.path.expandvars(tgt))
        if os.path.exists(tgt):
            res = {"path": tgt, "kind": "dir" if os.path.isdir(tgt) else "file",
                   "args": info.get("args") or "", "cwd": info.get("cwd") or "", "copied": False}
            ico = info.get("icon") or ""
            real = (ico if os.path.exists(ico) else (shutil.which(ico) or "")) if ico else ""
            if real:
                res["icon_path"] = _persist_icon(real, store); res["icon_index"] = int(info.get("index") or 0)
            return res
    # hedef çözülemedi (Mağaza uygulaması, erişilemeyen ağ yolu...): kısayolun kendisini uygulamanın klasörüne kopyala
    return {"path": _copy_into(p, store), "kind": "file", "args": "", "cwd": "", "copied": True}


def item_fields(res):
    """resolve_shortcut sonucundan çubuk kaydına eklenecek alanlar."""
    out = {k: res[k] for k in ("args", "cwd", "icon_path") if res.get(k)}
    if res.get("icon_path"): out["icon_index"] = int(res.get("icon_index") or 0)
    return out


def entry_for_path(path, store_dir=None):
    """Başlat menüsü sabitleme kaydı (name/launch/icon|kind + isteğe bağlı args/cwd/icon_loc/icon_index)."""
    path = os.path.normpath(path)
    name = os.path.basename(path.rstrip("\\/")) or path
    if os.path.isfile(path): name = os.path.splitext(name)[0]
    res = resolve_shortcut(path, store_dir)
    target = res["path"] if res else path
    entry = {"name": name, "launch": target}
    if (res and res["kind"] == "dir") or (not res and os.path.isdir(path)): entry["kind"] = "folder"
    else: entry["icon"] = target
    if res:
        if res.get("args"): entry["args"] = res["args"]
        if res.get("cwd"): entry["cwd"] = res["cwd"]
        if res.get("icon_path"): entry["icon_loc"] = res["icon_path"]; entry["icon_index"] = int(res.get("icon_index") or 0)
    return entry


def migrate_item(item, store_dir=None):
    """Eskiden .lnk yoluyla eklenmiş çubuk kaydını yerinde gerçek hedefe çevirir. Değiştiyse True."""
    if not is_transient_shortcut(item.get("path", ""), store_dir): return False
    res = resolve_shortcut(item["path"], store_dir)
    if not res: return False
    for k in ("args", "cwd", "icon_path", "icon_index"): item.pop(k, None)
    item["path"], item["kind"] = res["path"], res["kind"]
    item.update(item_fields(res))
    return True


def migrate_pin(pin, store_dir=None):
    """Eskiden .lnk yoluyla sabitlenmiş Başlat kaydını yerinde gerçek hedefe çevirir (ad ve diğer alanlar korunur)."""
    if not is_transient_shortcut(pin.get("launch", ""), store_dir): return False
    new = entry_for_path(pin["launch"], store_dir)
    for k in ("kind", "icon", "args", "cwd", "icon_loc", "icon_index"): pin.pop(k, None)
    pin["launch"] = new["launch"]
    pin.update({k: v for k, v in new.items() if k in ("kind", "icon", "args", "cwd", "icon_loc", "icon_index")})
    return True
