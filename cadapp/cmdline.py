"""Komut satırı: son mesajlar + istem + giriş kutusu."""
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget


class _Edit(QLineEdit):
    escaped = Signal()
    space_enter = staticmethod(lambda: True)   # Space Enter yerine geçsin mi (ana pencere belirler)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:          # yazılanı sil ve komutu iptal et (AutoCAD gibi)
            self.clear()
            self.escaped.emit()
            return
        if e.key() == Qt.Key_Space and not e.modifiers() and self.space_enter():
            self.returnPressed.emit()
            return
        super().keyPressEvent(e)

    def event(self, e):
        # Ctrl+Z / Ctrl+Y kutunun kendi geri almasına değil, çizimin geri almasına gitsin
        if e.type() == QEvent.ShortcutOverride and (e.matches(QKeySequence.Undo) or e.matches(QKeySequence.Redo)):
            e.ignore()
            return True
        return super().event(e)


class CommandLine(QWidget):
    submitted = Signal(str)
    escaped = Signal()

    def __init__(self):
        super().__init__()
        self.hist = QPlainTextEdit()
        self.hist.setReadOnly(True)
        self.hist.setMaximumHeight(70)
        self.hist.setMaximumBlockCount(200)
        self.prompt = QLabel("Komut:")
        self.edit = _Edit()
        self.edit.returnPressed.connect(self._submit)
        self.edit.escaped.connect(self.escaped)
        row = QHBoxLayout()
        row.addWidget(self.prompt)
        row.addWidget(self.edit, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.addWidget(self.hist)
        lay.addLayout(row)

    def _submit(self):
        text = self.edit.text()
        self.edit.clear()
        if text.strip():
            self.hist.appendPlainText(f"{self.prompt.text()} {text}")
        self.submitted.emit(text)

    def log(self, text):
        self.hist.appendPlainText(text)

    def set_prompt(self, text):
        self.prompt.setText(text)

    def focus_with(self, text=""):
        self.edit.setFocus()
        if text:
            self.edit.insert(text)
