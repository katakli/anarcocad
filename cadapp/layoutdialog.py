"""Düzen (pafta) oluşturma ve sayfa ayarları penceresi."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
                               QLineEdit, QVBoxLayout)

from .layouts import PAPERS, paper_info


class LayoutDialog(QDialog):
    def __init__(self, parent, names, name="", paper=None, landscape=True, creating=True):
        super().__init__(parent)
        self.names, self.old = {n.lower() for n in names}, name
        self.setWindowTitle("Yeni düzen" if creating else "Sayfa ayarları")
        f = QFormLayout()
        self.name = QLineEdit(name)
        f.addRow("Düzen adı", self.name)
        self.paper = QComboBox()
        self.paper.addItems(list(PAPERS))
        if paper in PAPERS:
            self.paper.setCurrentText(paper)
        f.addRow("Kâğıt boyutu", self.paper)
        self.orient = QComboBox()
        self.orient.addItems(["Yatay", "Dikey"])
        self.orient.setCurrentIndex(0 if landscape else 1)
        f.addRow("Yön", self.orient)
        self.fit = QCheckBox("Tüm çizimi sığdır")
        self.fit.setChecked(True)
        self.fit.toggled.connect(lambda on: self.scale.setEnabled(not on))
        f.addRow("Pencere", self.fit)
        self.scale = QDoubleSpinBox()
        self.scale.setDecimals(4); self.scale.setRange(0.0001, 1e7); self.scale.setValue(1.0); self.scale.setEnabled(False)
        f.addRow("1 kâğıt mm =", self.scale)
        v = QVBoxLayout(self)
        v.addLayout(f)
        v.addWidget(QLabel("Ölçek: 1 kâğıt mm kaç model birimi. Model birimi mm ise 1:50 için 50,\nmetre ise 1:50 için 0,05 yazın."))
        if not creating:
            warn = QLabel("Uyarı: sayfa ayarı uygulanınca düzendeki pencereler silinir ve tek bir yeni pencere konur.")
            warn.setWordWrap(True)
            v.addWidget(warn)
        self.err = QLabel("")
        v.addWidget(self.err)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self):
        n = self.name.text().strip()
        if not n:
            self.err.setText("Ad boş olamaz.")
        elif n.lower() in self.names and n.lower() != self.old.lower():
            self.err.setText("Bu adda bir düzen var.")
        else:
            self.accept()

    def result_values(self):
        return (self.name.text().strip(), self.paper.currentText(), self.orient.currentIndex() == 0,
                None if self.fit.isChecked() else self.scale.value())


def current_paper(lo):
    """Düzenin kâğıdı (ad ya da None) ve yönü."""
    info = paper_info(lo)
    w, h = sorted(info["page"])[::-1][0], sorted(info["page"])[0]
    name = next((n for n, (pw, ph) in PAPERS.items() if abs(pw - w) < 2 and abs(ph - h) < 2), None)
    return name, info["page"][0] >= info["page"][1]
