"""Başsız düzenleme testi: komut satırı + fare olayları ile çiz, seç, sil, geri al."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QMouseEvent
from PySide6.QtCore import Qt, QPointF, QEvent
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, v = w.editor, w.view
def say(t):
    w._submitted(t)
def n(): return len(w.cad.msp)
def click(world, btn=Qt.LeftButton):
    s = v.viewportTransform().map(QPointF(*world))
    g = v.viewport().mapToGlobal(s)
    for kind in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
        b = btn if kind != QEvent.MouseMove else Qt.NoButton
        bs = btn if kind == QEvent.MouseButtonPress else Qt.NoButton
        ev = QMouseEvent(kind, s, g, b, bs, Qt.NoModifier)
        {QEvent.MouseMove: v.mouseMoveEvent, QEvent.MouseButtonPress: v.mousePressEvent, QEvent.MouseButtonRelease: v.mouseReleaseEvent}[kind](ev)
ok = lambda c, m: print(("TAMAM  " if c else "HATA   ") + m)
v.scale(0.1, 0.1); v.centerOn(500, 300)
say("l"); say("0,0"); say("1000,0"); say("@0,600"); say(""); ok(n() == 2, f"line komutu 2 çizgi çizdi ({n()})")
say("rect"); say("200,100"); say("@300,150"); ok(n() == 3, f"dikdörtgen ({n()})")
say("c"); say("500,300"); say("100"); ok(n() == 4, f"daire ({n()})")
say("a"); say("0,0"); say("100,100"); say("200,0"); ok(n() == 5, f"yay ({n()})")
say("pl"); say("0,700"); say("100,800"); say("200,700"); say("c"); ok(n() == 6, f"kapalı polilin ({n()})")
print("türler:", sorted(e.dxftype() for e in w.cad.msp))
# tıklayarak seç
click((500, 400)); click((500, 400)); 
ed.cancel()
click((1000, 300))   # ilk çizginin ortası (1000,0)-(1000,600)
ok(len(ed.selection) == 1 and ed.selection[0].dxftype() == "LINE", f"tıkla-seç: {[e.dxftype() for e in ed.selection]}")
say("e"); ok(n() == 5, f"sil ({n()})")
ed.undo(); ok(n() == 6, f"geri al ({n()})")
ed.redo(); ok(n() == 5, f"yinele ({n()})")
ed.undo(); ok(n() == 6, "tekrar geri al")
# fare ile çizgi çiz (nesne yakalama: uç noktaya)
say("l"); click((1000, 0)); click((1500, 0)); ed.handle_text(""); ok(n() == 7, f"fareyle çizgi ({n()})")
last = list(w.cad.msp)[-1]; print("  son çizgi:", tuple(last.dxf.start), tuple(last.dxf.end))
# pencere seçimi
ed.clear_selection(); ed.set_selection(ed.select_window((-10, -10, 1100, 700), crossing=False)); print("  pencere (içinde):", len(ed.selection))
w.grab().save(sys.argv[1])
