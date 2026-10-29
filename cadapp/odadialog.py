"""DWG desteği (ODA File Converter) durumu ve ayarı. ODA, AnarcoCAD ile birlikte dağıtılmaz: kullanıcı kendisi kurar, uygulama tanır."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
                               QPushButton, QVBoxLayout)

from . import oda


class OdaDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DWG desteği (ODA File Converter)")
        self.resize(560, 330)
        v = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.status)
        note = QLabel("DWG dosyalarını açmak ve kaydetmek için Open Design Alliance’ın ücretsiz “ODA File Converter” programı gerekir. "
                      "Lisansı gereği AnarcoCAD ile birlikte verilemez; kendiniz indirip kurun. Kurulunca uygulama onu otomatik tanır "
                      "(Downloads / İndirilenler, ~/Applications, /opt, PATH). DXF dosyaları ODA olmadan da çalışır.")
        note.setWordWrap(True)
        v.addWidget(note)
        row = QHBoxLayout()
        for text, fn in (("İndirme sayfasını aç", self._open_site), ("Dosya seç…", self._pick), ("Yeniden tara", self._rescan),
                         ("Dene", self._test)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)
        self.clear_btn = QPushButton("Elle seçilen yolu sil")
        self.clear_btn.clicked.connect(self._clear)
        v.addWidget(self.clear_btn)
        v.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        v.addWidget(bb)
        self._refresh()

    def _refresh(self):
        i = oda.info()
        if i["path"]:
            ver = f" (sürüm {i['version']})" if i["version"] else ""
            self.status.setText(f"<b>Hazır{ver}</b><br>{i['path']}<br><i>{i['source']}</i>")
        else:
            self.status.setText("<b>ODA File Converter bulunamadı.</b><br>Şimdilik yalnız DXF açılıp kaydedilebilir.")
        self.clear_btn.setVisible(bool(oda.user_path()))

    def _open_site(self):
        QDesktopServices.openUrl(QUrl(oda.DOWNLOAD_URL))

    def _pick(self):
        path, _ = QFileDialog.getOpenFileName(self, "ODA File Converter’ı seçin", str(oda.Path.home()), "Tüm dosyalar (*)")
        if not path:
            return
        try:
            oda.set_user_path(path)
        except oda.OdaError as ex:
            QMessageBox.warning(self, "Seçilemedi", str(ex))
        self._refresh()

    def _rescan(self):
        oda.find_converter(rescan=True)
        self._refresh()

    def _clear(self):
        oda.set_user_path("")
        self._refresh()

    def _test(self):
        if not oda.find_converter():
            QMessageBox.information(self, "ODA yok", "Önce ODA File Converter’ı kurun ya da seçin.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            ok, msg, secs = oda.self_test(lambda: QApplication.processEvents())
        finally:
            QApplication.restoreOverrideCursor()
        (QMessageBox.information if ok else QMessageBox.warning)(self, "Sınama", f"{msg}\n({secs:.1f} sn)")
