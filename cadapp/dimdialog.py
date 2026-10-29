"""Ölçü ayarları penceresi."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QLabel, QSpinBox)

from .dimension import PAPER_BASE_GAP_MM, PAPER_TEXT_MM, STYLE, UNIT_FACTOR

MY = "Ayarlarım (aşağıdaki değerler)"


class DimDialog(QDialog):
    def __init__(self, ed, parent=None):
        super().__init__(parent)
        self.ed, s = ed, ed.dim
        self.setWindowTitle("Ölçü ayarları")
        form = QFormLayout(self)
        self.style = QComboBox()
        self.style.addItem(MY)
        self.style.addItems(sorted((d.dxf.name for d in ed.cad.doc.dimstyles if d.dxf.name != STYLE), key=str.lower))
        self.style.setCurrentText(s.style if s.style and s.style in ed.cad.doc.dimstyles else MY)
        self.scale = QSpinBox(); self.scale.setRange(1, 10000); self.scale.setValue(s.scale); self.scale.setPrefix("1 : ")
        self.unit = QComboBox(); self.unit.addItems(list(UNIT_FACTOR)); self.unit.setCurrentText(s.unit)
        self.text_h = QDoubleSpinBox(); self.text_h.setDecimals(4); self.text_h.setRange(0.0001, 1e9); self.text_h.setValue(s.text_h)
        self.gap = QDoubleSpinBox(); self.gap.setDecimals(4); self.gap.setRange(0.0001, 1e9); self.gap.setValue(s.base_gap)
        self.dec = QSpinBox(); self.dec.setRange(0, 8); self.dec.setValue(s.dec)
        self.lfac = QDoubleSpinBox(); self.lfac.setDecimals(6); self.lfac.setRange(1e-9, 1e9); self.lfac.setValue(s.lfac)
        self.tick = QCheckBox("Eğik çizgi (kapalıysa ok)"); self.tick.setChecked(s.tick)
        form.addRow("Stil", self.style)
        form.addRow("Çizim ölçeği", self.scale)
        form.addRow("Çizim birimi", self.unit)
        form.addRow("Yazı yüksekliği (çizim birimi)", self.text_h)
        form.addRow("Taban ölçü aralığı (çizim birimi)", self.gap)
        form.addRow("Ondalık basamak", self.dec)
        form.addRow("Gösterim çarpanı", self.lfac)
        form.addRow("Uç biçimi", self.tick)
        form.addRow(QLabel(f"Ölçek ve birim, kâğıtta {PAPER_TEXT_MM} mm yazıya göre yazı yüksekliğini hesaplar; elle değiştirebilirsiniz.\n"
                           "Gösterim çarpanı: mm çizimde metreyi görmek için 0,001 (0.001) yazın.\n"
                           "Dosyanın kendi stilini seçerseniz yukarıdaki değerler kullanılmaz."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.scale.valueChanged.connect(self._recalc)
        self.unit.currentTextChanged.connect(self._recalc)
        self.style.currentTextChanged.connect(self._toggle)
        self._toggle()

    def _recalc(self, *_):
        k = self.scale.value() * UNIT_FACTOR[self.unit.currentText()]
        self.text_h.setValue(PAPER_TEXT_MM * k)
        self.gap.setValue(PAPER_BASE_GAP_MM * k)

    def _toggle(self, *_):
        mine = self.style.currentText() == MY
        for w in (self.scale, self.unit, self.text_h, self.gap, self.dec, self.lfac, self.tick):
            w.setEnabled(mine)

    def accept(self):
        s = self.ed.dim
        s.style = None if self.style.currentText() == MY else self.style.currentText()
        s.scale, s.unit, s.text_h, s.base_gap = self.scale.value(), self.unit.currentText(), self.text_h.value(), self.gap.value()
        s.dec, s.lfac, s.tick = self.dec.value(), self.lfac.value(), self.tick.isChecked()
        super().accept()
