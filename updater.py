"""Güncelleme denetimi ve indirme (Qt'siz, yalnızca standart kütüphane).

Kaynak iki biçimde verilebilir:
  * "kullanici/depo"            -> GitHub'daki en son sürüm (Releases) kullanılır;
                                    sürüme eklenen *Setup*.exe dosyası kurulum dosyası sayılır.
  * "https://.../latest.json"   -> kendi barındırdığın JSON bildirimi:
        {"version": "1.2.0", "url": "https://.../PixaDock-Setup.exe", "notes": "...",
         "page": "https://.../surum-notlari", "sha256": "<hex>", "size": 12345678}

Güvenlik: yalnızca https; indirme adresi GitHub ya da bildirimin kendi sunucusu olmalı; yönlendirmeler
aynı kurala göre denetlenir; bildirimde SHA-256 varsa indirilen dosya doğrulanır.
"""
import hashlib
import json
import os
import re
import socket
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from .version import __version__
from .i18n import tr

USER_AGENT = "PixaDock/" + __version__
ALLOW_LOCAL_HTTP = False                 # yalnızca testlerde True: http://127.0.0.1 adreslerine izin verir
MAX_DOWNLOAD = 500 * 1024 * 1024         # bu boyuttan büyük kurulum dosyası reddedilir
INSTALLER_ARGS = ["/SILENT", "/CLOSEAPPLICATIONS", "/NORESTART"]   # Inno Setup bağımsız değişkenleri


class UpdateError(Exception):
    """Kullanıcıya olduğu gibi gösterilebilecek (Türkçe) güncelleme hatası."""


@dataclass
class UpdateInfo:
    version: str
    notes: str = ""
    page: str = ""          # sürüm notları sayfası
    url: str = ""           # kurulum dosyası adresi (boş olabilir)
    sha256: str = ""
    size: int = 0
    name: str = ""
    source_host: str = ""   # bildirimin geldiği sunucu (indirme için güvenilir sayılır)


# ----------------------------------------------------------------- sürüm karşılaştırma
def parse_version(v):
    """'v1.2.3-beta' -> (1, 2, 3). Sayı bulunamazsa (0,)."""
    core = str(v).strip().split("+")[0].split("-")[0]
    nums = re.findall(r"\d+", core)
    return tuple(int(x) for x in nums) or (0,)


def is_newer(remote, local=__version__):
    a, b = parse_version(remote), parse_version(local)
    n = max(len(a), len(b))
    a += (0,) * (n - len(a)); b += (0,) * (n - len(b))
    return a > b


# ----------------------------------------------------------------- adres denetimi
def source_url(source):
    """'kullanici/depo' -> GitHub API adresi; 'https://...' -> aynen; boşsa None."""
    s = (source or "").strip()
    if not s: return None
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", s):
        return f"https://api.github.com/repos/{s}/releases/latest"
    return s


def _scheme_ok(url):
    p = urllib.parse.urlparse(url)
    if p.scheme == "https" and p.hostname: return True
    return bool(ALLOW_LOCAL_HTTP and p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost"))


def _host_ok(host, source_host):
    host = (host or "").lower()
    if not host: return False
    if source_host and host == source_host.lower(): return True
    return host in ("github.com", "githubusercontent.com") or host.endswith((".github.com", ".githubusercontent.com"))


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, check):
        super().__init__(); self._check = check

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self._check(newurl):
            raise UpdateError(tr("Güvenilmeyen bir adrese yönlendirme engellendi."))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, check, timeout):
    opener = urllib.request.build_opener(_SafeRedirect(check))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json, application/json, */*"})
    return opener.open(req, timeout=timeout)


def _net_error(e):
    if isinstance(e, UpdateError): return e
    if isinstance(e, urllib.error.HTTPError):
        return UpdateError(tr("Sürüm bulunamadı (404). Depo adı doğru mu, en az bir sürüm yayımlandı mı?") if e.code == 404
                           else tr("Sunucu hata verdi (HTTP {0}).").format(e.code))
    if isinstance(e, (socket.timeout, TimeoutError)): return UpdateError(tr("Sunucu zamanında yanıt vermedi."))
    if isinstance(e, urllib.error.URLError): return UpdateError(tr("Sunucuya ulaşılamadı: {0}").format(e.reason))
    return UpdateError(tr("Ağ hatası: {0}").format(e))


# ----------------------------------------------------------------- denetim
def fetch_json(url, timeout=10):
    if not _scheme_ok(url): raise UpdateError(tr("Güncelleme adresi https:// ile başlamalı."))
    try:
        with _open(url, _scheme_ok, timeout) as r:
            raw = r.read(2_000_000)
        return json.loads(raw.decode("utf-8"))
    except (UpdateError, ValueError) as e:
        raise e if isinstance(e, UpdateError) else UpdateError(tr("Sunucudan geçersiz (JSON olmayan) yanıt geldi."))
    except Exception as e:
        raise _net_error(e)


def pick_asset(assets):
    """GitHub sürüm dosyaları arasından kurulum (.exe) dosyasını seçer; Setup içeren ad tercih edilir."""
    exes = [a for a in (assets or []) if str(a.get("name", "")).lower().endswith(".exe")]
    for a in exes:
        if "setup" in a["name"].lower() or "install" in a["name"].lower(): return a
    return exes[0] if exes else None


def parse_release(data):
    """GitHub 'releases/latest' yanıtını ya da özel JSON bildirimini UpdateInfo'ya çevirir."""
    if not isinstance(data, dict): raise UpdateError(tr("Tanınmayan güncelleme bildirimi."))
    if "tag_name" in data:                                  # GitHub biçimi
        if data.get("draft") or data.get("prerelease"): raise UpdateError(tr("Henüz kararlı bir sürüm yayımlanmamış."))
        a = pick_asset(data.get("assets")) or {}
        digest = str(a.get("digest") or "")
        return UpdateInfo(version=str(data["tag_name"]).lstrip("vV"), notes=str(data.get("body") or ""),
                          page=str(data.get("html_url") or ""), url=str(a.get("browser_download_url") or ""),
                          sha256=digest[7:].lower() if digest.startswith("sha256:") else "",
                          size=int(a.get("size") or 0), name=str(a.get("name") or ""))
    if "version" in data:                                   # özel bildirim
        url = str(data.get("url") or "")
        return UpdateInfo(version=str(data["version"]).lstrip("vV"), notes=str(data.get("notes") or ""),
                          page=str(data.get("page") or ""), url=url, sha256=str(data.get("sha256") or "").lower(),
                          size=int(data.get("size") or 0), name=os.path.basename(urllib.parse.urlparse(url).path))
    raise UpdateError(tr("Tanınmayan güncelleme bildirimi."))


def check_latest(source, timeout=10):
    """Kaynaktaki en son sürümü getirir (daha yeni olup olmadığına bakmaz)."""
    url = source_url(source)
    if not url: raise UpdateError(tr("Güncelleme kaynağı ayarlanmamış."))
    info = parse_release(fetch_json(url, timeout))
    info.source_host = urllib.parse.urlparse(url).hostname or ""
    if not re.search(r"\d", info.version): raise UpdateError(tr("Bildirimdeki sürüm numarası anlaşılamadı."))
    return info


# ----------------------------------------------------------------- zamanlama politikası
def should_auto_check(cfg, default_source="", now=None, hours=24):
    """Açılışta/aralıklarla otomatik denetim zamanı geldi mi?"""
    if not cfg.get("update_auto", True): return False
    if not ((cfg.get("update_source") or default_source or "").strip()): return False
    last = float(cfg.get("update_last_check", 0) or 0)
    return (time.time() if now is None else now) - last >= hours * 3600


def should_offer(info, cfg, local=__version__, manual=False):
    """Kullanıcıya gösterilmeli mi? (otomatik denetimde 'bu sürümü atla' kararına uyulur)"""
    if not is_newer(info.version, local): return False
    return manual or info.version != cfg.get("update_skip")


# ----------------------------------------------------------------- indirme
def download(info, progress=None, cancel=None, dest_dir=None, timeout=20):
    """Kurulum dosyasını indirir. Dönen: (dosya_yolu, doğrulandı_mı). progress(indirilen, toplam); cancel() True -> iptal."""
    if not info.url: raise UpdateError(tr("Bu sürüm için indirilebilir bir kurulum dosyası yok."))
    check = lambda u: _scheme_ok(u) and _host_ok(urllib.parse.urlparse(u).hostname, info.source_host)
    if not check(info.url): raise UpdateError(tr("İndirme adresi güvenilir değil (https ve GitHub/kaynak sunucusu olmalı)."))
    name = re.sub(r"[^\w.\-]", "_", info.name or os.path.basename(urllib.parse.urlparse(info.url).path) or "PixaDock-Setup.exe")
    name = re.sub(r"\.{2,}", "_", name).lstrip(".") or "PixaDock-Setup.exe"      # ".." ve gizli dosya adı oluşmasın
    if not name.lower().endswith(".exe"): name += ".exe"
    folder = os.path.join(dest_dir or tempfile.gettempdir(), "PixaDock-update-" + re.sub(r"[^\w.\-]", "_", info.version))
    os.makedirs(folder, exist_ok=True)
    dest, part = os.path.join(folder, name), os.path.join(folder, name) + ".part"
    h = hashlib.sha256(); done = 0
    try:
        with _open(info.url, check, timeout) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or info.size or 0)
            if total > MAX_DOWNLOAD: raise UpdateError(tr("Kurulum dosyası beklenenden çok büyük, indirme durduruldu."))
            while True:
                if cancel and cancel(): raise UpdateError(tr("İndirme iptal edildi."))
                chunk = r.read(64 * 1024)
                if not chunk: break
                done += len(chunk)
                if done > MAX_DOWNLOAD: raise UpdateError(tr("Kurulum dosyası beklenenden çok büyük, indirme durduruldu."))
                f.write(chunk); h.update(chunk)
                if progress: progress(done, total)
        if done == 0: raise UpdateError(tr("İndirilen dosya boş."))
        if info.sha256 and h.hexdigest().lower() != info.sha256.lower():
            raise UpdateError(tr("İndirilen dosyanın SHA-256 özeti beklenenle eşleşmiyor; dosya silindi."))
        os.replace(part, dest)
        return dest, bool(info.sha256)
    except Exception as e:
        try: os.remove(part)
        except OSError: pass
        raise _net_error(e)


def installer_command(path):
    return [path] + INSTALLER_ARGS
