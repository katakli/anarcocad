"""Yazdırma penceresi (önizlemeli) ve pencere seçme aracı."""
import math
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QVBoxLayout)

from . import pentable
from . import printing as P
from .pendialog import PenDialog
from . import tools
from .tools import Tool

PICK = 2          # exec() sonucu: kullanıcı "Pencere seç" dedi


class PrintWindowTool(Tool):
    """İki köşe tıklayarak yazdırılacak alanı belirler; bitince ed.print_window_cb(pencere) çağrılır."""
    NAME = "YAZDIR"

    def prompt(self):
        return "YAZDIR  Pencerenin " + ("ikinci" if self.pts else "birinci") + " köşesi:"

    def last(self):
        return self.pts[-1] if self.pts else None

    def on_point(self, p):
        if not self.pts:
            self.pts.append(p)
            self.ed.toolChanged.emit()
            return
        a = self.pts[0]
        if abs(p[0] - a[0]) < 1e-9 or abs(p[1] - a[1]) < 1e-9:
            self.ed.message.emit("Pencere sıfır genişlikte olamaz.")
            return
        win = (min(a[0], p[0]), min(a[1], p[1]), max(a[0], p[0]), max(a[1], p[1]))
        cb = self.ed.print_window_cb
        self.ed.end_tool()
        if cb:
            cb(win)

    def preview(self, cur):
        if not self.pts:
            return []
        a = self.pts[0]
        return [[a, (cur[0], a[1]), cur, (a[0], cur[1]), a]]


tools.TOOLS["printwin"] = PrintWindowTool


class PrintDialog(QDialog):
    def __init__(self, win, s, lay_name=None):
        super().__init__(win)
        self.win_, self.s = win, s
        self.lay_name = lay_name          # düzen yazdırma: kâğıt/alan/ölçek düzenin sayfa kurulumundan gelir
        self.ed, self.view, self.cad = win.editor, win.view, win.cad
        self.setWindowTitle("Yazdır")
        self.resize(980, 640)
        self._ps, self._ps_key, self._win = None, None, None
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        form = QFormLayout()
        self.printer = QComboBox()
        self.printer.addItem("PDF dosyası")
        self.printer.addItems(QPrinterInfo.availablePrinterNames())
        if s.printer and self.printer.findText(s.printer) >= 0:
            self.printer.setCurrentText(s.printer)
        self.paper = QComboBox(); self.paper.addItems(list(P.PAPERS)); self.paper.setCurrentText(s.paper)
        self.orient = QComboBox()
        for label, key in (("Otomatik", "auto"), ("Yatay", "landscape"), ("Dikey", "portrait")):
            self.orient.addItem(label, key)
        self.orient.setCurrentIndex(self.orient.findData(s.orient))
        self.margin = QComboBox(); self.margin.setEditable(True)
        self.margin.addItems(["0", "5", "10", "15", "20"]); self.margin.setCurrentText(f"{s.margin:g}")
        self.area = QComboBox()
        for label, key in (("Pencere", "window"), ("Tüm çizim", "extents"), ("Şu anki görünüm", "view")):
            self.area.addItem(label, key)
        self.area.setCurrentIndex(self.area.findData(s.area))
        self.pick = QPushButton("Pencere seç…")
        self.pick.clicked.connect(lambda: self.done(PICK))
        arow = QHBoxLayout(); arow.addWidget(self.area, 1); arow.addWidget(self.pick)
        self.scale = QComboBox(); self.scale.setEditable(True)
        self.scale.addItem("Sığdır"); self.scale.addItems(P.SCALES)
        self.scale.setCurrentText("Sığdır" if s.scale == "fit" else s.scale)
        self.unit = QComboBox(); self.unit.addItems(list(P.UNIT_MM)); self.unit.setCurrentText(s.unit)
        self.color = QComboBox(); self.color.addItems(["Siyah-beyaz", "Renkli"]); self.color.setCurrentIndex(0 if s.mono else 1)
        self.tables = [None] + pentable.available()
        self.pens = QComboBox(); self.pens.addItem("Yok (nesne renkleri)")
        for t in self.tables[1:]:
            self.pens.addItem(t.name)
        self.pens.addItem("Dosyadan…")
        self.pen_edit = QPushButton("Düzenle…"); self.pen_edit.clicked.connect(self._edit_pens)
        prow = QHBoxLayout(); prow.addWidget(self.pens, 1); prow.addWidget(self.pen_edit)
        self.weights = QCheckBox("Çizgi kalınlıklarını kullan"); self.weights.setChecked(s.weights)
        form.addRow("Yazıcı", self.printer)
        form.addRow("Kâğıt", self.paper)
        form.addRow("Yön", self.orient)
        form.addRow("Kenar boşluğu (mm)", self.margin)
        form.addRow("Alan", arow)
        form.addRow("Ölçek", self.scale)
        form.addRow("Çizim birimi", self.unit)
        form.addRow("Renk", self.color)
        form.addRow("Kalem tablosu", prow)
        form.addRow("", self.weights)
        left.addLayout(form)
        if lay_name:
            for wdg in (self.paper, self.orient, self.margin, arow, self.scale, self.unit):
                form.setRowVisible(wdg, False)
            self.pick.hide(); self.area.hide()
            self.setWindowTitle(f"Yazdır — düzen “{lay_name}”")
        self.info = QLabel(); self.info.setWordWrap(True)
        left.addWidget(self.info)
        left.addStretch(1)
        buttons = QHBoxLayout()
        self.go = QPushButton("Yazdır"); self.go.setDefault(True); self.go.clicked.connect(self._print)
        close = QPushButton("Kapat"); close.clicked.connect(self.reject)
        buttons.addStretch(1); buttons.addWidget(close); buttons.addWidget(self.go)
        left.addLayout(buttons)
        root.addLayout(left, 0)
        self.preview = QLabel("Önizleme"); self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(640, 560)
        self.preview.setStyleSheet("QLabel { background: #888; }")
        root.addWidget(self.preview, 1)
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.setInterval(120)
        self._timer.timeout.connect(self._refresh)
        for w in (self.printer, self.paper, self.orient, self.area, self.unit, self.color, self.pens):
            w.currentIndexChanged.connect(self._changed)
        self.margin.currentTextChanged.connect(self._changed)
        self.scale.currentTextChanged.connect(self._changed)
        self.weights.toggled.connect(self._changed)
        self._read()
        QTimer.singleShot(0, self._refresh)

    # ---- ayarlar ----
    def _read(self):
        s = self.s
        s.printer = None if self.printer.currentIndex() == 0 else self.printer.currentText()
        s.paper, s.orient = self.paper.currentText(), self.orient.currentData()
        try:
            s.margin = max(0.0, float(self.margin.currentText().replace(",", ".")))
        except ValueError:
            pass
        s.area, s.unit = self.area.currentData(), self.unit.currentText()
        t = self.scale.currentText().strip()
        s.scale = "fit" if t.lower() in ("sığdır", "sigdir", "fit", "") else t
        s.mono, s.weights = self.color.currentIndex() == 0, self.weights.isChecked()
        i = self.pens.currentIndex()
        if i == len(self.tables):                        # Dosyadan…
            path, _ = QFileDialog.getOpenFileName(self, "Kalem tablosu", str(pentable.PEN_DIR), "Kalem tablosu (*.ctb *.json)")
            t = None
            if path:
                try:
                    t = pentable.PenTable.load(path)
                    self.tables.append(t); self.pens.blockSignals(True)
                    self.pens.insertItem(len(self.tables) - 1, t.name); self.pens.setCurrentIndex(len(self.tables) - 1)
                    self.pens.blockSignals(False)
                except Exception as ex:
                    QMessageBox.warning(self, "Açılamadı", str(ex))
            if t is None:
                self.pens.blockSignals(True); self.pens.setCurrentIndex(0); self.pens.blockSignals(False)
            i = self.pens.currentIndex()
        s.pens = self.tables[i] if i < len(self.tables) else None
        self.pen_edit.setEnabled(s.pens is not None)
        self.go.setText("PDF'e kaydet…" if s.printer is None else "Yazdır")
        self.pick.setEnabled(s.area == "window")

    def _edit_pens(self):
        if self.s.pens is None or self._ps is None:
            return
        if PenDialog(self.s.pens, self._ps.used_acis(), self).exec():
            self._timer.start()

    def _changed(self, *_):
        self._read()
        self._timer.start()

    def _refresh(self):
        s = self.s
        if self.lay_name:
            return self._refresh_layout()
        win = P.window_for(self.ed, self.view, s)
        if win is None or win[2] - win[0] <= 0 or win[3] - win[1] <= 0:
            self._win = None
            self.preview.setPixmap(QPixmap())
            self.preview.setText("Yazdırılacak alan yok.\n“Pencere seç…” ile alanı belirleyin.")
            self.info.setText("")
            self.go.setEnabled(False)
            return
        self._win = win
        lay = P.layout(win, s)
        mono = s.mono and s.pens is None             # kalem tablosu renk numaralarına bakar: renkli sahne gerekir
        key = (s.area, tuple(round(v, 6) for v in win), mono)
        if self._ps_key != key:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._ps = P.PrintScene(self.cad.doc, P.collect(self.ed, win, s), mono)
                self._ps_key = key
            finally:
                QApplication.restoreOverrideCursor()
        self._ps.pens = s.pens
        img = P.preview_image(self._ps, win, lay, s, longest=min(self.preview.width(), self.preview.height()) - 12)
        self.preview.setPixmap(QPixmap.fromImage(img))
        w_mm, h_mm = lay["size_mm"]
        n = lay["n"]
        txt = f"Ölçek 1:{n:.1f}".replace(".0", "") + f"\nÇizim kâğıtta {w_mm:.0f} × {h_mm:.0f} mm\nKâğıt {lay['page'][0]:.0f} × {lay['page'][1]:.0f} mm"
        if not lay["fits"]:
            txt += "\n⚠ Bu ölçekte çizim kâğıda sığmıyor; taşan kısım basılmaz."
        self.info.setText(txt)
        self.go.setEnabled(True)

    def _refresh_layout(self):
        from . import layouts
        s = self.s
        lo = self.cad.doc.layouts.get(self.lay_name)
        info = layouts.paper_info(lo)
        self._win, self._lay = info["win"], layouts.print_layout(info)
        mono = s.mono and s.pens is None
        key = (self.lay_name, mono)
        if self._ps_key != key:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._ps = P.PrintScene(self.cad.doc, None, mono, layout=lo)
                self._ps_key = key
            finally:
                QApplication.restoreOverrideCursor()
        self._ps.pens = s.pens
        lay = self._lay
        import copy
        s0 = copy.copy(s); s0.margin = 0.0
        img = P.preview_image(self._ps, self._win, lay, s0, longest=min(self.preview.width(), self.preview.height()) - 12)
        self.preview.setPixmap(QPixmap.fromImage(img))
        self.info.setText(f"Düzen kâğıdı {lay['page'][0]:.0f} × {lay['page'][1]:.0f} mm\nÖlçek {lay['k']:.4g} mm/birim (sayfa kurulumundan)")
        self.go.setEnabled(True)

    # ---- yazdır ----
    def _print(self):
        self._read()
        s, win = self.s, self._win
        if win is None:
            return
        lay = self._lay if self.lay_name else P.layout(win, s)
        path = None
        if s.printer is None:
            name = (self.cad.path.stem if self.cad.path else "cizim") + ".pdf"
            start = str((self.cad.path.parent if self.cad.path else Path.home()) / name)
            path, _ = QFileDialog.getSaveFileName(self, "PDF olarak kaydet", start, "PDF (*.pdf)")
            if not path:
                return
            if not path.lower().endswith(".pdf"):
                path += ".pdf"
        elif not lay["fits"] and QMessageBox.question(self, "Sığmıyor", "Çizim bu ölçekte kâğıda sığmıyor, taşan kısım basılmayacak. Devam edilsin mi?") != QMessageBox.Yes:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._ps.pens = s.pens
            pr = P.make_printer(s, path, lay)
            P.print_to(pr, self._ps, win, lay, s)
        except Exception as ex:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Yazdırılamadı", str(ex))
            return
        QApplication.restoreOverrideCursor()
        self.win_.statusBar().showMessage(f"PDF kaydedildi: {path}" if path else f"“{s.printer}” yazıcısına gönderildi.", 8000)
        self.accept()
