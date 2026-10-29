"""Çizgi tipi yöneticisi: yüklü çizgi tipleri, kütüphaneden yükleme, genel ölçek (LTSCALE)."""
from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import props

PREVIEW_W, PREVIEW_H, UNIT_PX = 220, 18, 25


def pattern_pixmap(pattern):
    """Desen: [toplam, d1, d2, …] (+ çizgi, − boşluk, 0 nokta)."""
    pm = QPixmap(PREVIEW_W, PREVIEW_H)
    pm.fill(Qt.white)
    p = QPainter(pm)
    pen = QPen(Qt.black, 2)
    pen.setCapStyle(Qt.FlatCap)
    p.setPen(pen)
    y = PREVIEW_H / 2
    seq = list(pattern[1:]) if len(pattern) > 1 else []
    if not seq:
        p.drawLine(QPointF(2, y), QPointF(PREVIEW_W - 2, y))
    else:
        x, i = 2.0, 0
        while x < PREVIEW_W - 2:
            v = seq[i % len(seq)]
            L = abs(v) * UNIT_PX
            if v > 0:
                p.drawLine(QPointF(x, y), QPointF(min(x + L, PREVIEW_W - 2), y))
            elif v == 0:
                p.drawPoint(QPointF(x, y))
            x += max(L, 1.0)
            i += 1
    p.end()
    return pm


class LibraryDialog(QDialog):
    def __init__(self, parent, entries):
        super().__init__(parent)
        self.setWindowTitle("Çizgi tipi yükle")
        self.entries = entries
        lay = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for n, desc, _pat in entries:
            self.list.addItem(f"{n}   —   {desc}")
        lay.addWidget(self.list)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(480, 360)

    def chosen(self):
        return [self.entries[i.row()] for i in self.list.selectedIndexes()]


class LinetypeDialog(QDialog):
    scaleApplied = Signal()

    def __init__(self, parent, ed):
        super().__init__(parent)
        self.doc = ed.cad.doc
        self._orig = float(self.doc.header.get("$LTSCALE", 1.0))
        self.setWindowTitle("Çizgi tipleri")
        self.resize(560, 460)
        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Ad", "Görünüm", "Açıklama"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.setColumnWidth(0, 120)
        self.table.setColumnWidth(1, PREVIEW_W + 6)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        load = QPushButton("Kütüphaneden yükle…")
        load.clicked.connect(self._load)
        row.addWidget(load)
        row.addStretch(1)
        lay.addLayout(row)
        form = QFormLayout()
        self.ltscale = QDoubleSpinBox(); self.ltscale.setDecimals(4); self.ltscale.setRange(1e-6, 1e6)
        self.ltscale.setValue(float(self.doc.header.get("$LTSCALE", 1.0)))
        suggest = QPushButton("Çizime göre öner"); suggest.setToolTip("Çizimin boyuna göre: kesik çizgi desenleri çizimin yaklaşık %1'i kadar görünür")
        suggest.clicked.connect(self._suggest)
        apply_ = QPushButton("Uygula"); apply_.setToolTip("Pencereyi kapatmadan çizime uygular")
        apply_.clicked.connect(self._apply)
        srow = QHBoxLayout(); srow.addWidget(self.ltscale, 1); srow.addWidget(suggest); srow.addWidget(apply_)
        form.addRow("Genel çizgi tipi ölçeği (LTSCALE)", srow)
        lay.addLayout(form)
        lay.addWidget(QLabel("Çizgi tipi desenleri çizim biriminde tanımlıdır; mm çizimlerde çizgiler çok küçük görünürse LTSCALE'i artırın (örn. 50)."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._fill()

    def _fill(self):
        names = sorted((l for l in self.doc.linetypes if l.dxf.name.upper() not in (props.BYLAYER, props.BYBLOCK)), key=lambda l: l.dxf.name.lower())
        self.table.setRowCount(len(names))
        for r, lt in enumerate(names):
            self.table.setItem(r, 0, QTableWidgetItem(lt.dxf.name))
            lab = QLabel()
            try:
                lab.setPixmap(pattern_pixmap(_pattern(lt)))
            except Exception:
                pass
            self.table.setCellWidget(r, 1, lab)
            self.table.setItem(r, 2, QTableWidgetItem(lt.dxf.get("description", "")))
            self.table.setRowHeight(r, PREVIEW_H + 6)

    def _load(self):
        have = {l.dxf.name.upper() for l in self.doc.linetypes}
        entries = [e for e in props.library() if e[0].upper() not in have]
        if not entries:
            QMessageBox_info(self, "Kütüphanedeki tüm çizgi tipleri zaten yüklü.")
            return
        d = LibraryDialog(self, entries)
        if d.exec():
            for n, desc, pat in d.chosen():
                self.doc.linetypes.add(n, pattern=pat, description=desc)
            self._fill()

    def _suggest(self):
        from .view import extent_diag
        diag = extent_diag(self.doc)
        if diag > 0:
            self.ltscale.setValue(max(1e-4, min(1e5, float(f"{diag / 50 / 19.05:.2g}"))))     # DASHED periyodu (19,05 birim) ≈ çizim köşegeninin %2'si
            self._apply()

    def _apply(self):
        self.doc.header["$LTSCALE"] = self.ltscale.value()
        self.scaleApplied.emit()

    def reject(self):
        if float(self.doc.header.get("$LTSCALE", 1.0)) != self._orig:        # Uygula ile denenen ölçek geri alınır
            self.doc.header["$LTSCALE"] = self._orig
            self.scaleApplied.emit()
        super().reject()

    def accept(self):
        self.doc.header["$LTSCALE"] = self.ltscale.value()
        super().accept()


def _pattern(lt):
    """ezdxf Linetype → [0, +çizgi, −boşluk, …] (boşsa sürekli çizgi)."""
    seq = list(lt.pattern_tags.compile())
    return [0.0] + [v if i % 2 == 0 else -v for i, v in enumerate(seq)] if seq else [0.0]


def QMessageBox_info(parent, text):
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information(parent, "Çizgi tipleri", text)
