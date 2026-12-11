"""Çalan medya (GSMTC/PowerShell), pil/denetleyici yoklayıcıları ve NowPlaying parçası."""
import base64
import json
import os
import subprocess
import threading
from PyQt6.QtCore import (QObject, QPointF, QRectF, Qt, pyqtSignal)
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPixmap, QPolygonF)
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QVBoxLayout, QWidget)
from .widgets import IconButton
from .winapi import (VK_NEXT, VK_PLAY, VK_PREV, press)
from .theme import (px, ss)
from .i18n import tr


# ----------------------------- ANA PENCERE -----------------------------
# ----------------------------- ÇALAN MEDYA -----------------------------
# Windows'un "Global System Media Transport Controls" oturumunu (Spotify, tarayıcı, VLC...) PowerShell ile okur.
# Ek kurulum gerekmez; arka planda tek bir powershell süreci çalışır.
MEDIA_PS = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) {
  $t = $asTaskGeneric.MakeGenericMethod($type).Invoke($null, @($op))
  $t.Wait(-1) | Out-Null
  $t.Result
}
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
$mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
$propType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]
$streamType = [Windows.Storage.Streams.IRandomAccessStreamWithContentType]
$mgr = Await ($mgrType::RequestAsync()) $mgrType
$lastKey = ''; $haveThumb = $false; $tries = 0
while ($true) {
  try {
    $s = $mgr.GetCurrentSession()
    if ($null -eq $s) { Write-Output '{"active":false}'; $lastKey = '' }
    else {
      $p = Await ($s.TryGetMediaPropertiesAsync()) $propType
      $st = [int]$s.GetPlaybackInfo().PlaybackStatus
      $key = "$($p.Title)|$($p.Artist)|$($s.SourceAppUserModelId)"
      $o = @{ active = $true; title = [string]$p.Title; artist = [string]$p.Artist; status = $st; app = [string]$s.SourceAppUserModelId }
      if ($key -ne $lastKey) { $haveThumb = $false; $tries = 0; $lastKey = $key; $o.reset = $true }
      if ((-not $haveThumb) -and ($tries -lt 6) -and $p.Thumbnail) {
        $tries++
        try {
          $rs = Await ($p.Thumbnail.OpenReadAsync()) $streamType
          $net = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($rs)
          $ms = New-Object System.IO.MemoryStream
          $net.CopyTo($ms)
          if ($ms.Length -gt 0) { $o.thumb = [Convert]::ToBase64String($ms.ToArray()); $haveThumb = $true }
          $rs.Dispose()
        } catch {}
      }
      Write-Output ($o | ConvertTo-Json -Compress)
    }
  } catch { Write-Output '{"active":false}' }
  Start-Sleep -Milliseconds 1500
}
'''

PAD_PS = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
[Windows.Gaming.Input.RawGameController, Windows.Gaming.Input, ContentType = WindowsRuntime] | Out-Null
$key = '{104EA319-6EE2-4701-BD47-8DDBF425BBE5} 2'
$i = 0
while ($true) {
  $gp = @()
  try {
    foreach ($c in [Windows.Gaming.Input.RawGameController]::RawGameControllers) {
      $r = $c.TryGetBatteryReport()
      $pct = -1; $st = 0
      if ($r -ne $null) {
        $st = [int]$r.Status
        $rem = $r.RemainingCapacityInMilliwattHours; $full = $r.FullChargeCapacityInMilliwattHours
        if (($rem -ne $null) -and ($full -ne $null) -and ($full -gt 0)) { $pct = [int][math]::Round(100.0 * $rem / $full) }
      }
      $gp += @{ name = [string]$c.DisplayName; pct = $pct; status = $st }
    }
  } catch {}
  $out = @{ gp = $gp }
  if (($i % 4) -eq 0) {
    $bt = @()
    try {
      Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in 'Bluetooth', 'HIDClass', 'XboxComposite' } | ForEach-Object {
        $p = Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName $key
        if ($p -and ($p.Data -ne $null) -and ($p.Type -ne 'Empty')) { $bt += @{ name = [string]$_.FriendlyName; pct = [int]$p.Data } }
      }
    } catch {}
    $out.bt = $bt
  }
  Write-Output ($out | ConvertTo-Json -Compress -Depth 4)
  $i++
  Start-Sleep -Seconds 15
}
'''

class MediaPoller(QObject):
    SCRIPT = MEDIA_PS
    updated = pyqtSignal(dict)

    def __init__(self):
        super().__init__(); self.proc = None

    def start(self):
        if os.name == "nt": threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            enc = base64.b64encode(self.SCRIPT.encode("utf-16-le")).decode("ascii")
            self.proc = subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=0x08000000)
            for raw in self.proc.stdout:
                line = raw.decode("utf-8-sig", "replace").strip()
                if not line.startswith("{"): continue
                try: self.updated.emit(json.loads(line))
                except Exception: pass
        except Exception:
            pass

    def stop(self):
        try:
            if self.proc and self.proc.poll() is None: self.proc.terminate()
        except Exception:
            pass

class BatteryPoller(MediaPoller):
    SCRIPT = PAD_PS

class ArtLabel(QWidget):
    """Albüm kapağı: yuvarlak köşeli; kapak yoksa müzik notalı yer tutucu."""
    def __init__(self, size=36):
        super().__init__()
        self.pm = None; self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h), 8, 8); p.setClipPath(path)
        if self.pm is not None and not self.pm.isNull():
            pm = self.pm.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(0, 0, pm, (pm.width() - w) // 2, (pm.height() - h) // 2, w, h)
        else:
            g = QLinearGradient(0, 0, 0, h); g.setColorAt(0, QColor("#4b5563")); g.setColorAt(1, QColor("#1f2937"))
            p.fillRect(QRectF(0, 0, w, h), QBrush(g))
            p.scale(w / 36.0, h / 36.0); p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 210))
            p.drawEllipse(QRectF(10, 21, 9, 7)); p.drawRect(QRectF(17.5, 9, 2, 14))
            p.drawPolygon(QPolygonF([QPointF(19.5, 9), QPointF(27, 12.5), QPointF(27, 16.5), QPointF(19.5, 13)]))

class NowPlaying(QWidget):
    """[kapak] [parça / sanatçı] [önceki  oynat/duraklat  sonraki]"""
    size_changed = pyqtSignal()
    TEXT_W = 150

    def __init__(self):
        super().__init__()
        self._active = False
        self.text_w = px(self.TEXT_W)
        self._f_title = QFont(); self._f_title.setBold(True); self._f_artist = QFont()
        self._lay = QHBoxLayout(self)
        self.art = ArtLabel(36); self._lay.addWidget(self.art)
        self.textbox = QWidget()
        tl = QVBoxLayout(self.textbox); tl.setContentsMargins(0, 0, 0, 0); tl.setSpacing(0)
        self.title = QLabel(""); self.artist = QLabel("")
        tl.addWidget(self.title); tl.addWidget(self.artist)
        self._lay.addWidget(self.textbox); self.textbox.setVisible(False)
        ctl = QHBoxLayout(); ctl.setSpacing(0)
        self.b_prev = IconButton("prev", tr("Önceki"), size=30, icon=18, scalable=True)
        self.b_play = IconButton("play", tr("Oynat / Duraklat"), size=34, icon=22, scalable=True)
        self.b_next = IconButton("next", tr("Sonraki"), size=30, icon=18, scalable=True)
        self.b_prev.clicked.connect(lambda _=False: press(VK_PREV))
        self.b_play.clicked.connect(lambda _=False: press(VK_PLAY))
        self.b_next.clicked.connect(lambda _=False: press(VK_NEXT))
        for b in (self.b_prev, self.b_play, self.b_next): ctl.addWidget(b)
        self._lay.addLayout(ctl)
        self.apply_scale()

    def apply_scale(self):
        """Ölçek değişince boyutları, yazı tiplerini ve boşlukları yeniden uygular."""
        self.text_w = px(self.TEXT_W)
        self._f_title.setPixelSize(px(12)); self._f_artist.setPixelSize(px(10))
        self._lay.setContentsMargins(px(2), 0, px(2), 0); self._lay.setSpacing(px(8))
        self.art.setFixedSize(px(36), px(36)); self.art.update()
        self.textbox.setFixedWidth(self.text_w)
        ss(self.title, f"color:#ffffff; font-size:{px(12)}px; font-weight:700;")
        ss(self.artist, f"color:#aab6c4; font-size:{px(10)}px;")
        self.b_prev.set_scaled(30, 18); self.b_play.set_scaled(34, 22); self.b_next.set_scaled(30, 18)

    def on_data(self, d):
        active = bool(d.get("active"))
        if active != self._active:
            self._active = active; self.textbox.setVisible(active); self.size_changed.emit()
        if not active:
            self.art.pm = None; self.art.update(); self.b_play.kind = "play"; self.b_play.update(); self.setToolTip("")
            return
        title = d.get("title") or tr("Bilinmeyen parça")
        artist = d.get("artist") or str(d.get("app", "")).split("!")[0].replace(".exe", "")
        if d.get("reset"): self.art.pm = None
        if d.get("thumb"):
            pm = QPixmap()
            try: ok = pm.loadFromData(base64.b64decode(d["thumb"]))
            except Exception: ok = False
            if ok and not pm.isNull(): self.art.pm = pm
        self.title.setText(QFontMetrics(self._f_title).elidedText(title, Qt.TextElideMode.ElideRight, self.text_w))
        self.artist.setText(QFontMetrics(self._f_artist).elidedText(artist, Qt.TextElideMode.ElideRight, self.text_w))
        self.setToolTip(f"{title}\n{artist}" if artist else title)
        self.b_play.kind = "pause" if d.get("status") == 4 else "play"; self.b_play.update()
        self.art.update()
