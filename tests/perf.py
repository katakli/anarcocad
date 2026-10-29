"""Büyük dosyada açma / çizme / kaydırma süresi ölçümü."""
import os, sys, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QMouseEvent
from PySide6.QtCore import Qt, QPointF, QPoint, QEvent
from cadapp.main_window import MainWindow
from cadapp.document import CadDocument
app = QApplication([]); w = MainWindow(); w.resize(1400, 850); w.show(); app.processEvents()
t = time.time(); cad = CadDocument.open(sys.argv[1]); print("açma %.1fs" % (time.time() - t), flush=True)
t = time.time(); w.load(cad); app.processEvents(); print("sahne kurma + ilk çizim %.1fs, öğe: %d" % (time.time() - t, len(w.view.scene().items())), flush=True)
v = w.view
t = time.time(); v.invalidate(); v.viewport().repaint(); print("tam yeniden çizim: %.0f ms" % ((time.time() - t) * 1000), flush=True)
# kaydırma: orta tuşla 40 hareket
c = QPointF(700, 400)
def ev(kind, pos, btn=Qt.MiddleButton, btns=Qt.MiddleButton):
    return QMouseEvent(kind, pos, v.viewport().mapToGlobal(pos), btn, btns, Qt.NoModifier)
v.mousePressEvent(ev(QEvent.MouseButtonPress, c))
t = time.time()
for i in range(40):
    v.mouseMoveEvent(ev(QEvent.MouseMove, c + QPointF(i * 7, i * 3), Qt.NoButton))
    v.viewport().repaint()
print("kaydırma: %.1f ms/kare (40 kare)" % ((time.time() - t) / 40 * 1000), flush=True)
t = time.time()
v.mouseReleaseEvent(ev(QEvent.MouseButtonRelease, c, Qt.MiddleButton, Qt.NoButton)); v.viewport().repaint()
print("bırakınca son çizim: %.0f ms" % ((time.time() - t) * 1000), flush=True)
w.grab().save(sys.argv[2]); print("görüntü kaydedildi", flush=True)
