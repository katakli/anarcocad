"""Esc (komut satırı odaktayken de) ve sağ tık (Enter / son komutu tekrarla)."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
import tempfile; os.environ["HOME"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QMouseEvent
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 650); w.show(); app.processEvents()
ed, v, msp, edit = w.editor, w.view, w.cad.msp, w.cmd.edit
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def mouse(world, btn):
    p = v.viewportTransform().map(QPointF(*world))
    for kind in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
        b = btn if kind != QEvent.MouseMove else Qt.NoButton
        bs = btn if kind == QEvent.MouseButtonPress else Qt.NoButton
        e = QMouseEvent(kind, p, v.viewport().mapToGlobal(p), b, bs, Qt.NoModifier)
        {QEvent.MouseMove: v.mouseMoveEvent, QEvent.MouseButtonPress: v.mousePressEvent, QEvent.MouseButtonRelease: v.mouseReleaseEvent}[kind](e)
name = lambda: type(ed.tool).__name__ if ed.tool else None
v.scale(0.1, 0.1); v.centerOn(100, 100); ed.osnap = False

# --- Esc, komut satırı odaktayken
edit.setFocus(); QTest.keyClicks(edit, "l"); QTest.keyClick(edit, Qt.Key_Return); ok(name() == "LineTool", "komut satırından çizgi başlatıldı")
QTest.keyClicks(edit, "0,0"); QTest.keyClick(edit, Qt.Key_Return)
QTest.keyClick(edit, Qt.Key_Escape); ok(name() is None, "komut satırı odaktayken Esc komutu iptal etti")
ok(w.cmd.prompt.text() == "Komut:", f"istem 'Komut:' oldu ('{w.cmd.prompt.text()}')")
ok(len(msp) == 0, "iptal edilen komut nesne oluşturmadı")
QTest.keyClicks(edit, "yazi"); QTest.keyClick(edit, Qt.Key_Escape); ok(edit.text() == "", "Esc yazılan metni de sildi")
# Esc: seçim aşamasındaki değiştirme komutu
ed.create("line", a=(0, 0), b=(50, 0)); ed.clear_selection(); w._submitted("m"); ok(name() == "MoveTool", "taşı seçim aşamasında")
edit.setFocus(); QTest.keyClick(edit, Qt.Key_Escape); ok(name() is None, "seçim aşamasında Esc iptal etti")
# Esc: çizim ekranı odaktayken (eski davranış bozulmadı)
v.setFocus(); w._submitted("c"); v.keyPressEvent(__import__("PySide6.QtGui", fromlist=["QKeyEvent"]).QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier, "")); ok(name() is None, "çizim ekranında Esc de iptal etti")
# Esc: komut yokken seçimi temizler
ed.set_selection(list(msp)); edit.setFocus(); QTest.keyClick(edit, Qt.Key_Escape); ok(not ed.selection, "komut yokken Esc seçimi temizledi")

# --- sağ tık: komut aktifken Enter
w._submitted("pl"); mouse((0, 0), Qt.LeftButton); mouse((100, 0), Qt.LeftButton); mouse((100, 60), Qt.LeftButton)
n0 = len(msp); mouse((100, 60), Qt.RightButton)
ok(name() is None and len(msp) == n0 + 1 and list(msp)[-1].dxftype() == "LWPOLYLINE", "komut aktifken sağ tık Enter gibi: polilini bitirdi")
# --- sağ tık: komut yokken son komutu (PL) tekrarla
mouse((300, 300), Qt.RightButton); ok(name() == "PolylineTool", f"komut yokken sağ tık son komutu tekrarladı ({name()})")
mouse((300, 300), Qt.RightButton); ok(name() is None, "sağ tık boş polilinle bitirdi (nesne yok)")
# başka komut sonrası son komut güncellenir
w._submitted("c"); ed.cancel(); mouse((300, 300), Qt.RightButton); ok(name() == "CircleTool", f"{name()} {ed.last_command} son komut güncellendi: sağ tık DAİRE'yi tekrarladı")
ed.cancel()
# seçim aşamasında sağ tık = Enter (seçimi onayla)
ed.set_selection([list(msp)[0]]); ed.clear_selection(); w._submitted("m"); mouse((0, 0), Qt.LeftButton)   # seçim
mouse((0, 0), Qt.RightButton); ok(name() == "MoveTool" and ed.tool.stage == 1, "seçim aşamasında sağ tık seçimi onayladı")
ed.cancel()
# grip komutunun son komut olmaması
w._submitted("l"); ed.cancel(); ed.set_selection(list(msp)[:1]); g = ed.get_grips()[0]; ed.start_grip(g); ed.cancel(); mouse((300, 300), Qt.RightButton)
ok(name() == "LineTool", "grip düzenlemesi 'son komut'u değiştirmedi")
ed.cancel()
# pan modunda sağ tık önce panı kapatır
v.set_pan_mode(True); mouse((300, 300), Qt.RightButton); ok(not v._pan_mode and name() is None, "pan modunda sağ tık yalnızca panı kapattı")
print("\nBAŞARISIZ:", fails)
