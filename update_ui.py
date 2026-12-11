"""Güncelleme arayüzü: açılışta/aralıklarla denetim, 'yeni sürüm var' penceresi, indirme ve kurulumu başlatma."""
import os
import subprocess
import sys
import threading
import time

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox, QProgressDialog

from .config import FROZEN, UPDATE_SOURCE
from .updater import (UpdateError, check_latest, download, installer_command, is_newer, should_auto_check,
                      should_offer, source_url)
from .util import crash
from .version import APP_NAME, __version__
from .winapi import open_path
from .i18n import tr

CHECK_EVERY_MS = 30 * 60 * 1000       # 30 dakikada bir "denetim zamanı geldi mi?" diye bakar (gerçek aralık 24 saat)
FIRST_CHECK_MS = 8000                 # açılıştan 8 sn sonra


class UpdateController(QObject):
    result = pyqtSignal(object, object, bool)        # (UpdateInfo | None, hata metni | None, elle_mi)
    progress = pyqtSignal(int, int)                  # (indirilen, toplam)
    downloaded = pyqtSignal(object, bool, object)    # (dosya yolu | None, doğrulandı_mı, hata | None)

    def __init__(self, bar):
        super().__init__()
        self.bar = bar; self._busy = False; self._cancel = False; self._dlg = None
        self.result.connect(self._on_result)
        self.progress.connect(self._on_progress)
        self.downloaded.connect(self._on_downloaded)
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick); self._timer.start(CHECK_EVERY_MS)
        QTimer.singleShot(FIRST_CHECK_MS, self._tick)

    # ---- kaynak / ayar ----
    @property
    def cfg(self):
        return self.bar.cfg

    def source(self):
        return (self.cfg.get("update_source") or UPDATE_SOURCE or "").strip()

    def set_auto(self, on):
        self.cfg["update_auto"] = bool(on); self.bar.save_cfg()

    def ask_source(self):
        with self.bar.busy():
            text, ok = QInputDialog.getText(None, tr("{0} — güncelleme kaynağı").format(APP_NAME),
                                            tr("GitHub deposu (kullanıcı/depo) ya da https:// ile başlayan JSON adresi:"),
                                            text=self.source())
        if not ok: return
        text = text.strip()
        if text and not (source_url(text) or "").startswith("https://"):
            self._box(QMessageBox.Icon.Warning, tr("Geçersiz kaynak"), tr("Kaynak 'kullanıcı/depo' biçiminde ya da https:// ile başlayan bir adres olmalı."))
            return
        self.cfg["update_source"] = text; self.cfg.pop("update_skip", None); self.bar.save_cfg()
        if text: self.check(manual=True)

    # ---- denetim ----
    def _tick(self):
        if should_auto_check(self.cfg, default_source=UPDATE_SOURCE): self.check(manual=False)

    def check(self, manual=True):
        src = self.source()
        if not src:
            if manual:
                self._box(QMessageBox.Icon.Information, tr("Güncelleme kaynağı yok"),
                          tr("Güncellemeleri denetlemek için önce bir kaynak ayarla:\nsağ tık → Güncelleme → Güncelleme kaynağı…"))
            return
        if self._busy: return
        self._busy = True

        def work():
            try: info, err = check_latest(src), None
            except UpdateError as e: info, err = None, str(e)
            except Exception as e: info, err = None, tr("Beklenmeyen hata: {0}").format(e)
            self.result.emit(info, err, manual)
        threading.Thread(target=work, daemon=True).start()

    def _on_result(self, info, err, manual):
        self._busy = False
        if err:
            if manual: self._box(QMessageBox.Icon.Warning, tr("Güncelleme denetlenemedi"), err)
            return
        self.cfg["update_last_check"] = time.time(); self.bar.save_cfg()
        if not is_newer(info.version):
            if manual: self._box(QMessageBox.Icon.Information, tr("Güncelsin"), tr("{0} güncel (sürüm {1}).").format(APP_NAME, __version__))
            return
        if should_offer(info, self.cfg, manual=manual): self._prompt(info)

    # ---- kullanıcıya sor ----
    def _prompt(self, info):
        can_install = bool(FROZEN and os.name == "nt" and info.url)
        box = QMessageBox(); box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(tr("{0} — güncelleme var").format(APP_NAME))
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.setText(tr("Yeni sürüm bulundu: {0}\nKurulu sürüm: {1}").format(info.version, __version__))
        if info.notes:
            box.setInformativeText(self._short(info.notes, 280)); box.setDetailedText(info.notes)
        if not can_install:
            box.setInformativeText((box.informativeText() + "\n\n" if info.notes else "") +
                                   (tr("Kaynak koddan çalıştığın için güncellemeyi sürüm sayfasından indirebilirsin.") if not FROZEN
                                    else tr("Bu sürümde indirilebilir kurulum dosyası yok.")))
        b_install = box.addButton(tr("İndir ve kur"), QMessageBox.ButtonRole.AcceptRole) if can_install else None
        b_page = box.addButton(tr("Sürüm sayfasını aç"), QMessageBox.ButtonRole.ActionRole) if info.page else None
        b_skip = box.addButton(tr("Bu sürümü atla"), QMessageBox.ButtonRole.DestructiveRole)
        b_later = box.addButton(tr("Sonra"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(b_install or b_page or b_later)
        with self.bar.busy(): box.exec()
        c = box.clickedButton()
        if b_install is not None and c is b_install: self._download(info)
        elif b_page is not None and c is b_page: open_path(info.page)
        elif c is b_skip: self.cfg["update_skip"] = info.version; self.bar.save_cfg()

    @staticmethod
    def _short(text, n):
        text = " ".join(str(text).split())
        return text if len(text) <= n else text[:n - 1] + "…"

    # ---- indirme / kurulum ----
    def _download(self, info):
        self._cancel = False
        dlg = QProgressDialog(tr("{0} sürümü indiriliyor…").format(info.version), tr("İptal"), 0, 100)
        dlg.setWindowTitle(APP_NAME); dlg.setMinimumDuration(0); dlg.setAutoClose(False); dlg.setAutoReset(False)
        dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        dlg.canceled.connect(lambda: setattr(self, "_cancel", True))
        self._dlg = dlg; dlg.setValue(0); dlg.show()

        def work():
            try:
                path, verified = download(info, progress=lambda d, t: self.progress.emit(int(d), int(t)), cancel=lambda: self._cancel)
                err = None
            except UpdateError as e: path, verified, err = None, False, str(e)
            except Exception as e: path, verified, err = None, False, tr("Beklenmeyen hata: {0}").format(e)
            self.downloaded.emit(path, verified, err)
        threading.Thread(target=work, daemon=True).start()

    def _on_progress(self, done, total):
        if self._dlg is None: return
        if total > 0: self._dlg.setValue(min(99, int(done * 100 / total)))
        self._dlg.setLabelText(tr("İndiriliyor… {0:.1f}").format(done / 1048576) + (f" / {total / 1048576:.1f} MB" if total else " MB"))

    def _on_downloaded(self, path, verified, err):
        if self._dlg is not None: self._dlg.close(); self._dlg = None
        if err:
            if not self._cancel: self._box(QMessageBox.Icon.Warning, tr("Güncelleme indirilemedi"), err)
            return
        if not verified:
            with self.bar.busy():
                r = QMessageBox.question(None, tr("Doğrulanamadı"),
                                         tr("Bu güncelleme kaynağı dosya özeti (SHA-256) vermiyor, bu yüzden indirilen dosyanın bütünlüğü doğrulanamadı.\n\nYine de kurulsun mu?"),
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes: return
        self._launch_installer(path)

    def _launch_installer(self, path):
        try:
            flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(installer_command(path), close_fds=True, creationflags=flags,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            crash(*sys.exc_info())
            self._box(QMessageBox.Icon.Warning, tr("Kurulum başlatılamadı"), tr("Kurulum dosyasını elle çalıştırabilirsin:\n{0}").format(path))
            return
        QTimer.singleShot(300, QApplication.quit)       # kurulum, çalışan programı kapatıp yeniler

    def _box(self, icon, title, text):
        box = QMessageBox(); box.setIcon(icon); box.setWindowTitle(f"{APP_NAME} — {title}"); box.setText(text)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        with self.bar.busy(): box.exec()
