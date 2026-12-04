"""Orta tuş basılıyken kısa kopmalar (bırak + hemen bas) kaydırmayı kesmemeli."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QMouseEvent
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
v = w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def mouse(kind, pos, btn=Qt.MiddleButton):
    b = btn if kind != QEvent.MouseMove else Qt.NoButton
    bs = btn if kind == QEvent.MouseButtonPress else (Qt.NoButton if kind == QEvent.MouseButtonRelease else btn)
    ev = QMouseEvent(kind, pos, v.viewport().mapToGlobal(pos), b, bs, Qt.NoModifier)
    {QEvent.MouseButtonPress: v.mousePressEvent, QEvent.MouseMove: v.mouseMoveEvent, QEvent.MouseButtonRelease: v.mouseReleaseEvent}[kind](ev)
def center(): c = v.mapToScene(v.viewport().rect().center()); return (c.x(), c.y())
s = abs(v.transform().m11()); c0 = center()
mouse(QEvent.MouseButtonPress, QPointF(300, 300))
for i in range(1, 6): mouse(QEvent.MouseMove, QPointF(300 + i * 10, 300))        # 50 px
mouse(QEvent.MouseButtonRelease, QPointF(350, 300))                              # sahte bırakma
ok(v._pan is not None, "bırakma hemen işlenmedi (bekleme penceresi)")
QTest.qWait(20)
mouse(QEvent.MouseButtonPress, QPointF(350, 300))                                # 20 ms sonra yeniden bas
for i in range(1, 6): mouse(QEvent.MouseMove, QPointF(350 + i * 10, 300))        # 50 px daha
mouse(QEvent.MouseButtonRelease, QPointF(400, 300))
QTest.qWait(30); mouse(QEvent.MouseButtonPress, QPointF(400, 300))               # bir kopma daha
for i in range(1, 6): mouse(QEvent.MouseMove, QPointF(400 + i * 10, 300))        # 50 px daha
mouse(QEvent.MouseButtonRelease, QPointF(450, 300))
ok(v._pan is not None, "ikinci kopmada da kaydırma sürüyor")
c1 = center(); moved = (c0[0] - c1[0]) * s
ok(abs(moved - 150) < 1.5, f"3 parça tek kaydırma gibi: toplam {moved:.1f} px (beklenen 150)")
QTest.qWait(150)
ok(v._pan is None, "gerçek bırakma (bekleme süresi geçti) kaydırmayı bitirdi")
# bırakmadan sonra fare oynarsa kaydırma durmuş olmalı
mouse(QEvent.MouseMove, QPointF(600, 300)); c2 = center(); ok(c2 == c1, "gerçek bırakmadan sonra fare hareketi kaydırmıyor")
# yeni basış yeni kaydırma başlatır
mouse(QEvent.MouseButtonPress, QPointF(600, 300)); mouse(QEvent.MouseMove, QPointF(560, 300)); mouse(QEvent.MouseButtonRelease, QPointF(560, 300)); QTest.qWait(120)
ok(center()[0] > c2[0], "yeni basış yeni kaydırma başlattı")
print("\nBAŞARISIZ:", fails)
