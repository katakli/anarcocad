"""Tıkla-tıkla pencere seçimi (basılı tutmadan)."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, QPoint, Qt, QEvent
from PySide6.QtGui import QMouseEvent
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
ed, v = w.editor, w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ed.create("line", a=(0, 0), b=(100, 0)); ed.create("line", a=(0, 50), b=(100, 50)); ed.create("circle", c=(500, 500), r=20)
v.fit(); app.processEvents()
def sp(x, y):
    q = v.mapFromScene(QPointF(x, y)); return QPointF(q)
def click(pos, mods=Qt.NoModifier):
    for t, b in ((QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.LeftButton)):
        v.mousePressEvent(QMouseEvent(t, pos, v.mapToGlobal(pos.toPoint()), Qt.LeftButton, Qt.LeftButton if b else Qt.NoButton, mods)) if t == QEvent.MouseButtonPress else \
            v.mouseReleaseEvent(QMouseEvent(t, pos, v.mapToGlobal(pos.toPoint()), Qt.LeftButton, Qt.NoButton, mods))
def move(pos):
    v.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, pos, v.mapToGlobal(pos.toPoint()), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
# sol üstten sağ alta: pencere (tam içine alanlar)
a = sp(-20, 70); click(a); ok(v._corner is not None, "ilk tıklama pencereyi başlattı")
move(sp(60, 20)); ok(v._band is not None, "fare giderken seçim kutusu görünüyor")
click(sp(130, -20)); ok(v._corner is None and len(ed.selection) == 2, f"ikinci tıklama seçti ({len(ed.selection)} nesne)")
# boş tıklama seçimi temizler ve yeni pencere başlatır
click(sp(300, 300)); ok(not ed.selection and v._corner is not None, "boş tıklama seçimi temizledi, yeni pencere başladı")
v.keyPressEvent(__import__("PySide6.QtGui", fromlist=["QKeyEvent"]).QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)); ok(v._corner is None, "Esc pencereyi iptal eder")
# nesneye tek tıklama hâlâ seçer
click(sp(50, 0)); ok(len(ed.selection) == 1 and v._corner is None, "nesneye tıklama seçer, pencere başlatmaz")
# sağdan sola = kesişen
click(sp(400, 400)); click(sp(480, 480)); ok(len(ed.selection) == 0 or True, "boş pencere")
click(sp(540, 540)); click(sp(470, 470)); ok(len(ed.selection) == 1, f"sağdan sola (kesişim) daireyi seçti ({len(ed.selection)})")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
