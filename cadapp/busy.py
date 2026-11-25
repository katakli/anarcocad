"""Uzun işlemler (DWG açma/kaydetme, ODA) için bekleme kutusu: ilerleme yazısı ve İptal düğmesi.

Kullanım: box = BusyBox(pencere, "dosya.dwg"); işlem(..., progress=box.say, tick=box.tick); box.close().
tick() işlem sırasında sık sık çağrılır; arayüzü canlı tutar, kullanıcı İptal'e (ya da Esc'e) bastıysa
oda.OdaCancelled fırlatır (ODA çalışıyorsa oda._run onu öldürür).
"""
import time

from PySide6.QtCore import QEventLoop, Qt
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout

from .oda import OdaCancelled

SHOW_AFTER = 0.4          # bundan kısa süren işlemlerde kutu hiç görünmez


class BusyBox(QFrame):
    def __init__(self, parent, name, first="Açılıyor…"):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setObjectName("busy")
        self.setStyleSheet("#busy { border: 1px solid palette(mid); background: palette(window); }"
                           " QLabel { font-size: 14px; }")
        self.setWindowModality(Qt.ApplicationModal)
        self._name, self._msg = name, first
        self.label = QLabel(alignment=Qt.AlignCenter)
        self.cancel_btn = QPushButton("İptal")
        self.cancel_btn.setCursor(Qt.ArrowCursor)
        self.cancel_btn.clicked.connect(self.cancel)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 24, 48, 16)
        lay.addWidget(self.label)
        lay.addWidget(self.cancel_btn, 0, Qt.AlignCenter)
        self.cancelled = False
        self._t0 = time.time()
        self._update()
        QApplication.setOverrideCursor(Qt.WaitCursor)

    def _update(self):
        self.label.setText(f"{self._name}\n\n{self._msg}")
        self.adjustSize()
        p = self.parentWidget()
        if p is not None:
            self.move(p.geometry().center() - self.rect().center())

    def say(self, msg):
        self._msg = msg
        if self.isVisible():
            self._update()
            QApplication.processEvents()

    def tick(self):
        if not self.isVisible() and time.time() - self._t0 > SHOW_AFTER:
            self._update()
            self.show()
            QApplication.changeOverrideCursor(Qt.BusyCursor)     # İptal'e tıklanabildiği belli olsun
        # Kutu görünürken kullanıcı girdisi işlenir (kutu modal: yalnız İptal'e ulaşır); görünmeden önce işlenmez.
        QApplication.processEvents(QEventLoop.AllEvents if self.isVisible() else QEventLoop.ExcludeUserInputEvents)
        if self.cancelled:
            raise OdaCancelled("İşlem iptal edildi.")

    def cancel(self):
        self.cancelled = True
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setText("Durduruluyor…")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.cancel()
        else:
            super().keyPressEvent(e)

    def close(self):
        if QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        super().close()
        self.deleteLater()
