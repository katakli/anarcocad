"""Space = Enter ve AutoCAD tarzı imleç."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtCore import QEvent
app = QApplication([]); w = MainWindow = None
from cadapp.main_window import MainWindow
w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
ed, v, msp, edit = w.editor, w.view, w.cad.msp, w.cmd.edit
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def key_view(k, text=""):
    v.keyPressEvent(QKeyEvent(QEvent.KeyPress, k, Qt.NoModifier, text))
# 1) komut satırı: "l" + Space → çizgi aracı başlar
edit.setFocus(); QTest.keyClicks(edit, "l"); QTest.keyClick(edit, Qt.Key_Space)
ok(type(ed.tool).__name__ == "LineTool", f"komut satırı: 'l'+Space → {type(ed.tool).__name__}")
QTest.keyClicks(edit, "0,0"); QTest.keyClick(edit, Qt.Key_Space)
QTest.keyClicks(edit, "100,0"); QTest.keyClick(edit, Qt.Key_Space)
ok(len(msp) == 1, f"komut satırı: noktalar Space ile girildi → {len(msp)} çizgi")
QTest.keyClick(edit, Qt.Key_Space)            # boş Space → çizgi aracını bitirir
ok(ed.tool is None, "boş Space aracı bitirdi")
QTest.keyClick(edit, Qt.Key_Space)            # boş Space → son komutu tekrarla
ok(type(ed.tool).__name__ == "LineTool", "boş Space son komutu (LINE) tekrarladı")
ed.cancel()
# 2) çizim ekranından: Space
key_view(Qt.Key_Space, " ")
ok(type(ed.tool).__name__ == "LineTool", "çizim ekranında Space son komutu tekrarladı")
ed.cancel()
# 3) blok adı: boşluk karakter olarak kalmalı
ed.set_selection(list(msp)); w._submitted("b"); w._submitted("0,0")
edit.setFocus(); QTest.keyClicks(edit, "Kapi"); QTest.keyClick(edit, Qt.Key_Space); QTest.keyClicks(edit, "A")
ok(edit.text() == "Kapi A", f"blok adında Space boşluk: '{edit.text()}'")
QTest.keyClick(edit, Qt.Key_Return); ok("Kapi A" in w.cad.doc.blocks, "boşluklu blok adı kabul edildi")
# 4) imleç: tuval ekran görüntüsü
v.setFocus(); ed.cancel()
pos = QPointF(500, 300)
v.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, pos, v.viewport().mapToGlobal(pos), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
ok(v.cursor().shape() == Qt.BlankCursor, "sistem imleci gizli")
def white(img): return sum(1 for x in range(img.width()) for y in range(img.height()) if img.pixelColor(x, y).red() > 240)
img = v.grab().toImage(); n1 = white(img); img.save(sys.argv[1] + "/imlec_pickbox.png")
ok(n1 > 40, f"imleç çiziliyor: {n1} beyaz piksel")
w._submitted("l"); img = v.grab().toImage(); n2 = white(img); img.save(sys.argv[1] + "/imlec_nokta.png")
ok(n2 > 40 and n2 < n1, f"nokta beklerken seçim kutusu yok (kutusuz: {n2} < kutulu: {n1})")
v.set_cross(100); v.grab().save(sys.argv[1] + "/imlec_100.png"); v.set_cross(5)
print("\nBAŞARISIZ:", fails)
