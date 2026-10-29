"""Kalem tablosu düzenleme penceresi."""
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QColorDialog, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QTableWidget, QVBoxLayout)

from .pentable import PenTable, aci_hex


class _ColorBtn(QPushButton):
    def __init__(self, hexcol):
        super().__init__()
        self.hexcol = hexcol
        self.clicked.connect(self._pick)
        self._show()

    def _show(self):
        if self.hexcol:
            self.setText(self.hexcol); self.setStyleSheet(f"QPushButton {{ background: {self.hexcol}; color: {'#fff' if QColor(self.hexcol).lightness() < 128 else '#000'}; }}")
        else:
            self.setText("nesnenin rengi"); self.setStyleSheet("")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.hexcol or "#000000"), self, "Baskı rengi")
        if c.isValid():
            self.hexcol = c.name()
            self._show()

    def contextMenuEvent(self, ev):          # sağ tık: nesnenin rengine dön
        self.hexcol = None
        self._show()


class PenDialog(QDialog):
    """table: PenTable (yerinde değiştirilir); acis: sahnede kullanılan renkler."""

    def __init__(self, table, acis, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Kalem tablosu")
        self.table = table
        self.rows = sorted(set(acis) | set(table.entries) | set(range(1, 10)))
        root = QVBoxLayout(self)
        nrow = QHBoxLayout(); nrow.addWidget(QLabel("Ad")); self.name = QLineEdit(table.name); nrow.addWidget(self.name)
        root.addLayout(nrow)
        root.addWidget(QLabel("Satır: AutoCAD renk numarası. Renk: sağ tık = nesnenin rengi. Kalınlık 0 = nesnenin kalınlığı."))
        self.grid = QTableWidget(len(self.rows) + 1, 3)
        self.grid.setHorizontalHeaderLabels(["Baskı rengi", "Kalınlık (mm)", "Kaynak"])
        self.grid.verticalHeader().setVisible(False)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.btns, self.spins = [], []
        for r, key in enumerate([None] + self.rows):
            col, lw = table.default if key is None else table.get(key)
            b = _ColorBtn(col); sp = QDoubleSpinBox(); sp.setRange(0, 5); sp.setDecimals(2); sp.setSingleStep(0.05); sp.setValue(lw or 0)
            self.grid.setCellWidget(r, 0, b); self.grid.setCellWidget(r, 1, sp)
            lab = QLabel("  Diğer renkler" if key is None else f"  {key}")
            if key is not None:
                pm = QPixmap(14, 14); pm.fill(QColor(aci_hex(key))); lab.setPixmap(pm); lab.setText("")
                lab.setToolTip(f"Renk {key}")
                self.grid.setVerticalHeaderItem(r, None)
            self.grid.setCellWidget(r, 2, lab)
            self.btns.append(b); self.spins.append(sp)
        root.addWidget(self.grid, 1)
        row = QHBoxLayout()
        save = QPushButton("Kaydet…"); save.clicked.connect(self._save)
        ok = QPushButton("Tamam"); ok.setDefault(True); ok.clicked.connect(self._apply)
        cancel = QPushButton("İptal"); cancel.clicked.connect(self.reject)
        row.addWidget(save); row.addStretch(1); row.addWidget(cancel); row.addWidget(ok)
        root.addLayout(row)
        self.resize(480, 520)

    def collect(self):
        t = self.table
        t.name = self.name.text().strip() or "Tablo"
        vals = [(b.hexcol, sp.value() or None) for b, sp in zip(self.btns, self.spins)]
        t.default = vals[0]
        t.entries = {k: v for k, v in zip(self.rows, vals[1:]) if v != (None, None)}

    def _apply(self):
        self.collect()
        self.accept()

    def _save(self):
        self.collect()
        p = self.table.save()
        self.setWindowTitle(f"Kalem tablosu — kaydedildi: {p.name}")
