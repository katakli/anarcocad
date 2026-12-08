"""Dosya sürükle-bırakla açılır; orta tuşa çift tık sığdırır, kaydırma sırasındaki tuş sıçraması sığdırmaz."""
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
os.environ["XDG_CACHE_HOME"] = tempfile.mkdtemp(prefix="cadcache_")
import ezdxf
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow

app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

tmp = tempfile.mkdtemp()
dxf = os.path.join(tmp, "surukle.dxf")
d = ezdxf.new(); d.modelspace().add_line((0, 0), (1000, 500)); d.saveas(dxf)
txt = os.path.join(tmp, "not.txt"); open(txt, "w").write("x")

def mime(*paths):
    m = QMimeData(); m.setUrls([QUrl.fromLocalFile(p) for p in paths]); return m

# görünüm bırakmayı kendisi almıyor: ana pencereye gider
ok(not w.view.acceptDrops() and not w.view.viewport().acceptDrops() and w.acceptDrops(), "bırakma ana pencerede")
m = mime(txt)
ev = QDragEnterEvent(QPoint(100, 100), Qt.CopyAction, m, Qt.LeftButton, Qt.NoModifier)
w.dragEnterEvent(ev)
ok(not ev.isAccepted(), "txt dosyası kabul edilmez")
m = mime(dxf)
ev = QDragEnterEvent(QPoint(100, 100), Qt.CopyAction, m, Qt.LeftButton, Qt.NoModifier)
w.dragEnterEvent(ev)
ok(ev.isAccepted(), "dxf kabul edilir")
n0 = w.doc_tabs.count()
w.dropEvent(QDropEvent(QPointF(100, 100), Qt.CopyAction, m, Qt.LeftButton, Qt.NoModifier))
for _ in range(20): app.processEvents()
ok(w.cad.path is not None and w.cad.path.name == "surukle.dxf" and len(w.cad.msp) == 1, f"bırakılan dosya yeni sekmede açıldı ({w.doc_tabs.count()} sekme)")

# orta tuş
v = w.view
v.fit(); app.processEvents()
fit_t = v.transform()
v.scale(0.2, 0.2); v.translate(5000, 3000); app.processEvents()
def mev(kind, pos, btn=Qt.MiddleButton, buttons=None):
    return QMouseEvent(kind, QPointF(*pos), QPointF(*pos), btn, buttons if buttons is not None else btn, Qt.NoModifier)
P = (400, 300)
v.mousePressEvent(mev(QMouseEvent.MouseButtonPress, P))
v.mouseReleaseEvent(mev(QMouseEvent.MouseButtonRelease, P, buttons=Qt.NoButton))
v.mouseDoubleClickEvent(mev(QMouseEvent.MouseButtonDblClick, P))
v.mouseReleaseEvent(mev(QMouseEvent.MouseButtonRelease, P, buttons=Qt.NoButton))
app.processEvents()
t = v.transform()
ok(abs(t.m11() - fit_t.m11()) < 1e-9 * max(1, abs(fit_t.m11())) and v._pan is None, "orta tuşa çift tık: sığdırdı, kaydırma bitti")

# kaydırma sırasında sıçrama: bas, sürükle, kısa bırak+bas (çift tık gibi gelir), sürüklemeye devam
v.scale(0.5, 0.5); app.processEvents()
s0 = v.transform().m11()
v.mousePressEvent(mev(QMouseEvent.MouseButtonPress, (400, 300)))
for x in range(400, 480, 10):
    v.mouseMoveEvent(mev(QMouseEvent.MouseMove, (x, 300), btn=Qt.NoButton, buttons=Qt.MiddleButton))
v.mouseReleaseEvent(mev(QMouseEvent.MouseButtonRelease, (480, 300), buttons=Qt.NoButton))
v.mouseDoubleClickEvent(mev(QMouseEvent.MouseButtonDblClick, (480, 300)))
ok(v._pan is not None and abs(v.transform().m11() - s0) < 1e-12, "kaydırırken sıçrama: sığdırmadı, kaydırma sürüyor")
c0 = v.mapToScene(v.viewport().rect().center())
v.mouseMoveEvent(mev(QMouseEvent.MouseMove, (520, 300), btn=Qt.NoButton, buttons=Qt.MiddleButton))
ok(v.mapToScene(v.viewport().rect().center()) != c0, "kaydırma devam etti")
v.mouseReleaseEvent(mev(QMouseEvent.MouseButtonRelease, (520, 300), buttons=Qt.NoButton))
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
