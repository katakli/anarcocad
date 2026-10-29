"""Yazı pencereleri: çok satırlı yazı / yazı düzenleme ve yazı stilleri."""
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFontComboBox, QFormLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
                               QVBoxLayout)

from . import texttool

_FONTS = None


def font_index():
    """{dosya adı (küçük harf): aile adı} ve {aile adı: dosya adı} — fontconfig'ten bir kez okunur."""
    global _FONTS
    if _FONTS is None:
        by_file, by_family = {}, {}
        try:
            out = subprocess.run(["fc-list", ":", "file", "family"], capture_output=True, text=True, timeout=20).stdout
            for line in out.splitlines():
                path, _, fam = line.partition(": ")
                fam = fam.split(",")[0].strip()
                base = Path(path).name
                by_file.setdefault(base.lower(), fam)
                by_family.setdefault(fam, base)
        except Exception:
            pass
        _FONTS = (by_file, by_family)
    return _FONTS


def font_file_for(family):
    by_file, by_family = font_index()
    if family in by_family:
        return by_family[family]
    if shutil.which("fc-match"):
        try:
            out = subprocess.run(["fc-match", "-f", "%{file}", family], capture_output=True, text=True, timeout=10).stdout
            if out:
                return Path(out).name
        except Exception:
            pass
    return family.replace(" ", "") + ".ttf"


def family_for_file(fname):
    return font_index()[0].get((fname or "").lower())


class TextDialog(QDialog):
    """Çok satırlı yazı oluşturma ya da TEXT/MTEXT düzenleme."""

    def __init__(self, parent, ed, entity=None, box=None):
        super().__init__(parent)
        self.ed, self.entity, self.box = ed, entity, box
        multi = box is not None or (entity is not None and entity.dxftype() == "MTEXT")
        self.multi = multi
        self.setWindowTitle("Çok satırlı yazı" if multi else "Yazıyı düzenle")
        self.resize(460, 340 if multi else 200)
        lay = QVBoxLayout(self)
        if multi:
            self.edit = QPlainTextEdit()
            lay.addWidget(self.edit, 1)
        else:
            self.edit = QLineEdit()
            lay.addWidget(self.edit)
        form = QFormLayout()
        self.style = QComboBox()
        self.style.addItems(sorted((s.dxf.name for s in ed.cad.doc.styles), key=str.lower))
        self.height = QDoubleSpinBox(); self.height.setDecimals(4); self.height.setRange(0.0001, 1e9)
        form.addRow("Yazı stili", self.style)
        form.addRow("Yazı yüksekliği", self.height)
        if entity is None:
            self.style.setCurrentText(ed.text.style)
            self.height.setValue(ed.text.height)
        else:
            d = entity.dxf
            self.style.setCurrentText(d.get("style", "Standard"))
            self.height.setValue(d.get("char_height", 0) if entity.dxftype() == "MTEXT" else d.get("height", ed.text.height))
            if entity.dxftype() == "MTEXT":
                self.edit.setPlainText(entity.text.replace("\\P", "\n"))
            else:
                self.edit.setText(d.text)
        lay.addLayout(form)
        if multi:
            lay.addWidget(QLabel("Ctrl+Enter: tamam. Biçim kodları (\\f, \\H …) olduğu gibi gösterilir."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.edit.setFocus()

    def keyPressEvent(self, e):
        if self.multi and e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.accept()
            return
        super().keyPressEvent(e)

    def content(self):
        return self.edit.toPlainText() if self.multi else self.edit.text()

    def accept(self):
        txt = self.content()
        if not txt.strip():
            return super().reject() if self.entity is None else None
        ed, style, h = self.ed, self.style.currentText(), self.height.value()
        if self.entity is None:                       # yeni çok satırlı yazı
            x, y, w = self.box
            ed.text.style, ed.text.height = style, h
            ed.create("mtext", text=txt.replace("\n", "\\P"), p=(x, y), h=h, width=w, style=style)
        else:
            e = self.entity
            n = e.copy()
            texttool.ensure_style(ed.cad.doc, style)
            n.dxf.style = style
            if e.dxftype() == "MTEXT":
                n.text = txt.replace("\n", "\\P")
                n.dxf.char_height = h
            else:
                n.dxf.text = txt
                n.dxf.height = h
            ed.replace([e], [n])
        super().accept()


class StyleDialog(QDialog):
    """Yazı stilleri: yazıtipi, genişlik çarpanı, eğiklik; yeni / sil / geçerli yap."""

    def __init__(self, parent, ed):
        super().__init__(parent)
        self.ed, self.doc = ed, ed.cad.doc
        self.setWindowTitle("Yazı stilleri")
        self.resize(620, 420)
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        left.addWidget(self.list, 1)
        for text, fn in (("Yeni…", self._new), ("Sil", self._delete), ("Geçerli yap", self._current)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            left.addWidget(b)
        root.addLayout(left, 1)
        right = QVBoxLayout()
        form = QFormLayout()
        self.font = QFontComboBox()
        self.fontfile = QLabel()
        self.width = QDoubleSpinBox(); self.width.setRange(0.1, 10); self.width.setDecimals(3); self.width.setValue(1.0)
        self.oblique = QDoubleSpinBox(); self.oblique.setRange(-85, 85); self.oblique.setSuffix("°")
        self.fixed = QDoubleSpinBox(); self.fixed.setRange(0, 1e9); self.fixed.setDecimals(4)
        self.fixed.setToolTip("0: yazı yüksekliği her yazıda sorulur")
        self.height = QDoubleSpinBox(); self.height.setRange(0.0001, 1e9); self.height.setDecimals(4); self.height.setValue(ed.text.height)
        form.addRow("Yazıtipi", self.font)
        form.addRow("Dosya", self.fontfile)
        form.addRow("Genişlik çarpanı", self.width)
        form.addRow("Eğiklik açısı", self.oblique)
        form.addRow("Sabit yükseklik (0: sor)", self.fixed)
        form.addRow("Yeni yazılarda varsayılan yükseklik", self.height)
        right.addLayout(form)
        self.sample = QLabel("Örnek: Ağaç İşçi Şöför 0123 ÇĞİÖŞÜ")
        self.sample.setMinimumHeight(60)
        self.sample.setAlignment(Qt.AlignCenter)
        right.addWidget(self.sample)
        right.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        root.addLayout(right, 2)
        self._edits = {}                  # ad -> (font dosyası, genişlik, eğiklik, sabit yükseklik)
        self._loading = True
        self._fill()
        self._loading = False
        self.list.currentTextChanged.connect(self._show)
        self.font.currentFontChanged.connect(lambda f: self._font_changed(f.family()))
        self._connect_changes()
        self._show(self.list.currentItem().text() if self.list.currentItem() else "")

    def _fill(self, select=None):
        self.list.clear()
        names = sorted((s.dxf.name for s in self.doc.styles), key=str.lower)
        for n in names:
            self.list.addItem(n + ("   (geçerli)" if n == self.ed.text.style else ""))
        target = select or self.ed.text.style
        for i, n in enumerate(names):
            if n == target:
                self.list.setCurrentRow(i)

    def _name(self, text=None):
        t = text if text is not None else (self.list.currentItem().text() if self.list.currentItem() else "")
        return t.replace("   (geçerli)", "")

    def _font_changed(self, family):
        self.fontfile.setText(font_file_for(family))
        self._store()
        self.sample.setFont(self.font.currentFont())

    def _store(self):
        n = self._name()
        if n and not self._loading:
            self._edits[n] = (self.fontfile.text(), self.width.value(), self.oblique.value(), self.fixed.value())

    def _show(self, text):
        n = self._name(text)
        if not n or n not in self.doc.styles:
            return
        self._loading = True
        s = self.doc.styles.get(n)
        font, w, ob, fx = self._edits.get(n, (s.dxf.get("font", ""), s.dxf.get("width", 1.0), s.dxf.get("oblique", 0.0), s.dxf.get("height", 0.0)))
        fam = family_for_file(font)
        if fam:
            self.font.setCurrentFont(QFont(fam))
        self.fontfile.setText(font)
        self.width.setValue(w); self.oblique.setValue(ob); self.fixed.setValue(fx)
        self.sample.setFont(self.font.currentFont())
        self._loading = False

    def _connect_changes(self):
        for w in (self.width, self.oblique, self.fixed):
            w.valueChanged.connect(lambda *_: self._store())

    def _new(self):
        name, ok = QInputDialog.getText(self, "Yeni yazı stili", "Stil adı:")
        name = name.strip()
        if not ok or not name:
            return
        if name in self.doc.styles:
            QMessageBox.warning(self, "Stil", "Bu adda bir stil zaten var.")
            return
        self.doc.styles.new(name, dxfattribs={"font": font_file_for(self.font.currentFont().family())})
        self._fill(name)

    def _delete(self):
        n = self._name()
        if n.lower() == "standard" or not n:
            QMessageBox.information(self, "Stil", "“Standard” silinemez.")
            return
        used = any(e.dxf.get("style", "") == n for e in self.doc.modelspace() if e.dxftype() in ("TEXT", "MTEXT"))
        if used:
            QMessageBox.information(self, "Stil", f"“{n}” çizimde kullanılıyor, silinemez.")
            return
        self.doc.styles.remove(n)
        if self.ed.text.style == n:
            self.ed.text.style = "Standard"
        self._edits.pop(n, None)
        self._fill()

    def _current(self):
        self.ed.text.style = self._name()
        self._fill(self.ed.text.style)

    def accept(self):
        self._store()
        for n, (font, w, ob, fx) in self._edits.items():
            if n in self.doc.styles:
                s = self.doc.styles.get(n)
                s.dxf.font, s.dxf.width, s.dxf.oblique, s.dxf.height = font, w, ob, fx
        self.ed.text.height = self.height.value()
        self.changed = bool(self._edits)
        super().accept()
