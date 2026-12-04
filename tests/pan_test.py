"""Pan aracı: sol tuşla sürükleyerek kaydırma."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QMouseEvent, QKeyEvent
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
v, ed = w.view, w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def mouse(kind, pos, btn=Qt.LeftButton):
    b = btn if kind != QEvent.MouseMove else Qt.NoButton
    bs = btn if kind == QEvent.MouseButtonPress else (Qt.NoButton if kind == QEvent.MouseButtonRelease else btn)
    ev = QMouseEvent(kind, pos, v.viewport().mapToGlobal(pos), b, bs, Qt.NoModifier)
    {QEvent.MouseButtonPress: v.mousePressEvent, QEvent.MouseMove: v.mouseMoveEvent, QEvent.MouseButtonRelease: v.mouseReleaseEvent}[kind](ev)
def center(): c = v.mapToScene(v.viewport().rect().center()); return (c.x(), c.y())
def drag(a, b, btn=Qt.LeftButton):
    mouse(QEvent.MouseButtonPress, a, btn)
    for i in range(1, 6): mouse(QEvent.MouseMove, a + (b - a) * i / 5, btn)
    mouse(QEvent.MouseButtonRelease, b, btn)

ok(not v._pan_mode and not w.pan_act.isChecked(), "başta pan modu kapalı")
w.pan_act.trigger(); ok(v._pan_mode and w.pan_act.isChecked(), "araç çubuğu Pan düğmesi modu açtı")
c0 = center(); s = abs(v.transform().m11())
drag(QPointF(400, 300), QPointF(500, 340))
c1 = center()
ok(abs((c0[0] - c1[0]) * s - 100) < 1.5 and abs((c1[1] - c0[1]) * s - 40) < 1.5, f"sol tuşla sürükleme: ekranda 100 sağa, 40 aşağı kaydı (Δ={(c0[0]-c1[0])*s:.1f}, {(c1[1]-c0[1])*s:.1f})")
ok(v._pan_mode, "sürükleme sonrası pan modu sürüyor (arka arkaya kaydırılabilir)")
drag(QPointF(400, 300), QPointF(300, 300)); c2 = center()
ok(c2[0] > c1[0], "ikinci sürükleme de kaydırdı")
ok(len(w.cad.msp) == 0 and not ed.selection, "pan sırasında seçim/çizim olmadı")
v.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier, "")); ok(not v._pan_mode and not w.pan_act.isChecked(), "Esc pan modundan çıktı")
# komut: P
w._submitted("p"); ok(v._pan_mode, "'p' komutu pan modunu açtı")
v.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, " ")); ok(not v._pan_mode, "Space/Enter pan modundan çıktı")
# normal modda sol tuş pan yapmaz
c3 = center(); drag(QPointF(400, 300), QPointF(500, 300)); ok(center() == c3, "pan kapalıyken sol sürükleme kaydırmaz")
# araç sürerken şeffaf pan
w._submitted("l"); w.pan_act.trigger(); drag(QPointF(400, 300), QPointF(450, 300))
ok(type(ed.tool).__name__ == "LineTool" and not ed.tool.pts, "çizgi aracı sürerken pan: araç bozulmadı, nokta eklenmedi")
w.pan_act.trigger(); ok(not v._pan_mode, "düğmeye tekrar basınca pan kapandı")
# orta tuş hâlâ çalışıyor
ed.cancel(); c4 = center(); drag(QPointF(400, 300), QPointF(450, 300), Qt.MiddleButton); ok(center()[0] < c4[0], "orta tuşla kaydırma hâlâ çalışıyor")
# --- Ctrl + sol tuş
def ctrl_drag(a, b):
    for kind, pos in [(QEvent.MouseButtonPress, a)] + [(QEvent.MouseMove, a + (b - a) * i / 5) for i in range(1, 6)] + [(QEvent.MouseButtonRelease, b)]:
        btn = Qt.LeftButton
        ev = QMouseEvent(kind, pos, v.viewport().mapToGlobal(pos), btn if kind != QEvent.MouseMove else Qt.NoButton,
                         btn if kind != QEvent.MouseButtonRelease else Qt.NoButton, Qt.ControlModifier)
        {QEvent.MouseButtonPress: v.mousePressEvent, QEvent.MouseMove: v.mouseMoveEvent, QEvent.MouseButtonRelease: v.mouseReleaseEvent}[kind](ev)
from PySide6.QtTest import QTest
QTest.qWait(150); ed.cancel(); w.cad.msp.clear() if False else None
n0 = len(w.cad.msp); c5 = center(); s = abs(v.transform().m11())
ctrl_drag(QPointF(400, 300), QPointF(500, 340)); c6 = center()
ok(abs((c5[0] - c6[0]) * s - 100) < 1.5 and abs((c6[1] - c5[1]) * s - 40) < 1.5, "Ctrl + sol tuş sürükleme kaydırdı (pan modu kapalıyken)")
QTest.qWait(150); ok(v._pan is None and not v._pan_mode, "bırakınca kaydırma bitti, pan modu açılmadı")
ok(len(w.cad.msp) == n0 and not ed.selection, "seçim ya da nesne oluşmadı")
w._submitted("l"); ctrl_drag(QPointF(400, 300), QPointF(450, 300)); QTest.qWait(150)
ok(type(ed.tool).__name__ == "LineTool" and not ed.tool.pts, "çizgi aracı sürerken Ctrl+sürükle: araç bozulmadı, nokta eklenmedi")
ed.cancel()
print("\nBAŞARISIZ:", fails)
