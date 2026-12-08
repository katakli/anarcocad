"""Geri bildirim: kullanıcı çalışmayan/eksik/sıkıntılı durumları bildirir.

Gönderim e-postayla (mailto): kullanıcının e-posta programı hazır metinle açılır. mailto ek dosya taşıyamadığı için
tam rapor (rapor.txt + ekran.png) bir klasöre yazılır ve klasör açılır; kullanıcı ekran görüntüsünü e-postaya sürükler.
Hata kaydı: yakalanmamış hatalar (traceback) bellekte son 20 tane tutulur ve hata.log dosyasına eklenir.
"""
import datetime
import platform
import sys
import traceback
from collections import deque
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QRadioButton, QVBoxLayout)

from .paths import config_dir

FEEDBACK_EMAIL = "bfkengineering2026@gmail.com"
KINDS = (("calismiyor", "Çalışmıyor / hata veriyor"), ("eksik", "Eksik özellik"), ("sikinti", "Sıkıntılı / zor kullanılıyor"))
MAX_MAIL = 1800          # mailto gövdesi: bazı e-posta programları uzun adresleri keser

_errors = deque(maxlen=20)


def log_path():
    return config_dir() / "hata.log"


def install_excepthook():
    """Yakalanmamış hataları kaydeder (Qt yuvalarındaki hatalar da sys.excepthook'tan geçer); eski davranış sürer."""
    old = sys.excepthook

    def hook(tp, val, tb):
        text = "".join(traceback.format_exception(tp, val, tb))
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _errors.append(f"[{stamp}]\n{text}")
        try:
            p = log_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists() and p.stat().st_size > 512 * 1024:       # büyümesin
                p.write_text(p.read_text(encoding="utf-8", errors="replace")[-256 * 1024:], encoding="utf-8")
            with p.open("a", encoding="utf-8") as f:
                f.write(f"[{stamp}]\n{text}\n")
        except Exception:
            pass
        old(tp, val, tb)

    sys.excepthook = hook


def recent_errors():
    return list(_errors)


def system_info(win=None):
    from . import __version__
    lines = [f"AnarcoCAD {__version__}", f"Sistem: {platform.platform()}", f"Python {platform.python_version()}"]
    try:
        import PySide6
        lines.append(f"Qt (PySide6) {PySide6.__version__}")
    except Exception:
        pass
    try:
        import ezdxf
        lines.append(f"ezdxf {ezdxf.__version__}")
    except Exception:
        pass
    if win is not None:
        try:
            lines.append("ODA: " + ("var" if "hazır" in win.oda_label.text() else "yok"))
        except Exception:
            pass
        try:
            n = len(list(win.cad.msp))
            kind = win.cad.path.suffix.upper().lstrip(".") if win.cad.path else "kaydedilmemiş"
            lines.append(f"Açık çizim: {kind}, {n} nesne")         # dosya adı gönderilmez (müşteri adı içerebilir)
        except Exception:
            pass
    return "\n".join(lines)


def recent_commands(win, n=50):
    try:
        return "\n".join(win.cmd.hist.toPlainText().splitlines()[-n:])
    except Exception:
        return ""


def build_report(kind, title, text, steps, sysinfo=None, commands=None, errors=None):
    parts = [f"Tür: {dict(KINDS).get(kind, kind)}", f"Başlık: {title or '-'}", "", "Açıklama:", text or "-"]
    if steps:
        parts += ["", "Nasıl oluyor (adımlar):", steps]
    if sysinfo:
        parts += ["", "--- Sistem ---", sysinfo]
    if commands:
        parts += ["", "--- Son komutlar ---", commands]
    if errors:
        parts += ["", "--- Hata kaydı ---", "\n".join(errors)]
    return "\n".join(parts)


def mailto_url(subject, body):
    if len(body) > MAX_MAIL:
        body = body[:MAX_MAIL] + "\n\n[…kısaltıldı: tam rapor ekteki rapor.txt dosyasında]"
    return f"mailto:{FEEDBACK_EMAIL}?subject={quote(subject)}&body={quote(body)}"


def report_dir():
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return Path(docs) / "AnarcoCAD geri bildirim" / stamp


class FeedbackDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Geri bildirim gönder")
        self.resize(560, 560)
        self.shot = win.grab() if win is not None else None          # pencere görüntüsü: bu pencere açılmadan önce
        self.saved_dir = None
        lay = QVBoxLayout(self)
        info = QLabel("Çalışmayan, eksik ya da kullanırken sıkıntı çıkaran bir şey mi var? Bize yazın.\n"
                      f"Bildirim e-posta programınızla {FEEDBACK_EMAIL} adresine gider; göndermeden önce görürsünüz.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        self.kind = QButtonGroup(self)
        for i, (key, label) in enumerate(KINDS):
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            rb.setChecked(i == 0)
            self.kind.addButton(rb)
            row.addWidget(rb)
        lay.addLayout(row)
        self.title = QLineEdit()
        self.title.setPlaceholderText("Kısa başlık (ör. “Tarama seçilemiyor”)")
        lay.addWidget(self.title)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Ne oldu? Ne bekliyordunuz?")
        lay.addWidget(self.text, 2)
        self.steps = QPlainTextEdit()
        self.steps.setPlaceholderText("Nasıl oluyor? (isteğe bağlı) Ör. 1) Dosyayı aç 2) H yaz 3) …")
        lay.addWidget(self.steps, 1)
        self.c_sys = QCheckBox("Sürüm ve sistem bilgisi ekle")
        self.c_shot = QCheckBox("Ekran görüntüsü ekle (klasöre kaydedilir, e-postaya siz sürüklersiniz)")
        self.c_cmd = QCheckBox("Son komutları ve hata kaydını ekle")
        for c in (self.c_sys, self.c_shot, self.c_cmd):
            c.setChecked(True)
            lay.addWidget(c)
        if self.shot is None:
            self.c_shot.setChecked(False)
            self.c_shot.setEnabled(False)
        lay.addWidget(QLabel("<small>Çizim dosyanız ve dosya adı gönderilmez.</small>"))
        bb = QDialogButtonBox()
        self.b_send = bb.addButton("E-postayla gönder", QDialogButtonBox.ActionRole)
        self.b_copy = bb.addButton("Metni kopyala", QDialogButtonBox.ActionRole)
        bb.addButton("Vazgeç", QDialogButtonBox.RejectRole)
        self.b_send.clicked.connect(self.send)
        self.b_copy.clicked.connect(self.copy)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    # testlerde değiştirilir
    open_url = staticmethod(QDesktopServices.openUrl)
    inform = staticmethod(QMessageBox.information)

    def kind_key(self):
        b = self.kind.checkedButton()
        return b.property("key") if b else "calismiyor"

    def report(self):
        cmd = self.c_cmd.isChecked()
        return build_report(self.kind_key(), self.title.text().strip(), self.text.toPlainText().strip(),
                            self.steps.toPlainText().strip(),
                            system_info(self.win) if self.c_sys.isChecked() else None,
                            recent_commands(self.win) if cmd else None,
                            recent_errors() if cmd else None)

    def subject(self):
        t = self.title.text().strip()
        return f"AnarcoCAD geri bildirim: {dict(KINDS)[self.kind_key()]}" + (f" — {t}" if t else "")

    def _empty(self):
        if not self.text.toPlainText().strip() and not self.title.text().strip():
            self.inform(self, "Geri bildirim", "Lütfen ne olduğunu kısaca yazın.")
            return True
        return False

    def save(self):
        """Raporu (ve isteğe bağlı ekran görüntüsünü) klasöre yazar; klasörü döndürür."""
        d = report_dir()
        d.mkdir(parents=True, exist_ok=True)
        (d / "rapor.txt").write_text(self.report(), encoding="utf-8")
        if self.c_shot.isChecked() and self.shot is not None:
            self.shot.save(str(d / "ekran.png"))
        self.saved_dir = d
        return d

    def copy(self):
        if self._empty():
            return
        QGuiApplication.clipboard().setText(self.report())
        self.inform(self, "Geri bildirim", f"Metin panoya kopyalandı. {FEEDBACK_EMAIL} adresine yapıştırıp gönderebilirsiniz.")

    def send(self):
        if self._empty():
            return
        try:
            d = self.save()
        except Exception as ex:
            d = None
            self.inform(self, "Geri bildirim", f"Rapor klasöre kaydedilemedi: {ex}")
        opened = self.open_url(QUrl(mailto_url(self.subject(), self.report())))
        has_shot = d is not None and (d / "ekran.png").exists()
        if d is not None and (has_shot or not opened):
            self.open_url(QUrl.fromLocalFile(str(d)))
        if opened:
            msg = "E-posta programınız açıldı; göndermeyi unutmayın."
            if has_shot:
                msg += f"\n\nEkran görüntüsü şu klasörde, e-postaya sürükleyin:\n{d}"
        else:
            QGuiApplication.clipboard().setText(self.report())
            msg = (f"E-posta programı açılamadı. Metin panoya kopyalandı; {FEEDBACK_EMAIL} adresine yapıştırıp gönderin."
                   + (f"\n\nRapor klasörü:\n{d}" if d else ""))
        self.inform(self, "Geri bildirim", msg)
        self.accept()
