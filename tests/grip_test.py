"""Tutamak (grip) düzenleme testi: komut/nokta girişi ve gerçek fare olaylarıyla."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPointF, QEvent
from PySide6.QtGui import QMouseEvent, QKeyEvent
from cadapp.main_window import MainWindow
from cadapp.grips import grips_for, apply_grip, GripTool
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, v, msp = w.editor, w.view, w.cad.msp
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def r(p): return tuple(round(float(x), 3) for x in p)
def clear(): ed.end_tool(); ed.set_selection(list(msp)); ed.erase(list(ed.selection)); ed._undo.clear()
def scr(world): return v.viewportTransform().map(QPointF(*world))
def ev(kind, pos, btn=Qt.LeftButton, mods=Qt.NoModifier):
    b = btn if kind != QEvent.MouseMove else Qt.NoButton
    bs = btn if kind != QEvent.MouseButtonRelease else Qt.NoButton
    if kind == QEvent.MouseMove: bs = Qt.NoButton
    e = QMouseEvent(kind, pos, v.viewport().mapToGlobal(pos), b, bs, mods)
    {QEvent.MouseButtonPress: v.mousePressEvent, QEvent.MouseMove: v.mouseMoveEvent, QEvent.MouseButtonRelease: v.mouseReleaseEvent}[kind](e)
def click(world): p = scr(world); ev(QEvent.MouseMove, p); ev(QEvent.MouseButtonPress, p); ev(QEvent.MouseButtonRelease, p)
v.scale(0.1, 0.1); v.centerOn(500, 300); app.processEvents()
ed.osnap = False

# --- çizgi: uç tutamağı, orta tutamağı
clear(); ln = ed.create("line", a=(0, 0), b=(100, 0)); ed.set_selection([ln])
g = ed.get_grips(); ok(len(g) == 3, f"çizgi 3 tutamak: {[x.kind for x in g]}")
n = apply_grip(g[1], (100, 50)); ok(r((n.dxf.end.x, n.dxf.end.y)) == (100, 50) and r((n.dxf.start.x, n.dxf.start.y)) == (0, 0), "uç tutamağı bitişi taşıdı")
n = apply_grip(g[2], (60, 20)); ok(r((n.dxf.start.x, n.dxf.start.y, n.dxf.end.x, n.dxf.end.y)) == (10, 20, 110, 20), "orta tutamak çizgiyi taşıdı")
# fareyle: tutamağa tıkla, başka yere tıkla
click((100, 0)); ok(isinstance(ed.tool, GripTool), "uç tutamağına tıklayınca sıcak oldu")
click((100, 80)); L = list(msp)
ok(len(L) == 1 and r((L[0].dxf.end.x, L[0].dxf.end.y)) == (100, 80), f"tıkla-tıkla: çizgi sonu (100,80) → {r((L[0].dxf.end.x, L[0].dxf.end.y))}")
ok(ed.tool is None and len(ed.selection) == 1, "bitince araç kapandı, yeni nesne seçili (tutamaklar görünür)")
ed.undo(); ok(r((list(msp)[0].dxf.end.x, list(msp)[0].dxf.end.y)) == (100, 0), "geri al")
ed.redo()
# sürükle-bırak
ed.set_selection(list(msp)); p0, p1 = scr((0, 0)), scr((-50, 40))
ev(QEvent.MouseMove, p0); ev(QEvent.MouseButtonPress, p0)
for i in range(1, 6): ev(QEvent.MouseMove, p0 + (p1 - p0) * i / 5)
ev(QEvent.MouseButtonRelease, p1); L = list(msp)
ok(r((L[0].dxf.start.x, L[0].dxf.start.y)) == (-50, 40) and ed.tool is None, f"sürükle-bırak: başlangıç (-50,40) → {r((L[0].dxf.start.x, L[0].dxf.start.y))}")
# Esc vazgeç
ed.set_selection(list(msp)); click((100, 80)); ok(isinstance(ed.tool, GripTool), "tutamak sıcak"); ed.cancel(); ok(ed.tool is None and r((list(msp)[0].dxf.end.x, list(msp)[0].dxf.end.y)) == (100, 80), "Esc vazgeçirdi, değişmedi")
# komut satırı: @dx,dy
ed.set_selection(list(msp)); click((100, 80)); w._submitted("@0,-30"); L = list(msp)
ok(r((L[0].dxf.end.x, L[0].dxf.end.y)) == (100, 50), f"@0,-30 ile göreli: {r((L[0].dxf.end.x, L[0].dxf.end.y))}")

# --- polilin
clear(); pl = ed.create("pline", pts=[(0, 0), (100, 0), (100, 100), (0, 100)], close=True); ed.set_selection([pl])
g = ed.get_grips(); ok(len(g) == 8, f"kapalı polilin: 4 köşe + 4 segment orta = {len(g)}")
n = apply_grip([x for x in g if x.kind == "vertex" and x.idx == 2][0], (150, 120))
ok([r(q[:2]) for q in n.get_points("xyseb")][2] == (150, 120), "köşe tutamağı köşeyi taşıdı")
n = apply_grip([x for x in g if x.kind == "seg" and x.idx == 1][0], (130, 50))      # sağ kenar (100,0)-(100,100): +30 sağa
P = [r(q[:2]) for q in n.get_points("xyseb")]; ok(P[1] == (130, 0) and P[2] == (130, 100) and P[0] == (0, 0), f"segment orta tutamağı kenarı taşıdı {P}")
n = apply_grip([x for x in g if x.kind == "seg" and x.idx == 3][0], (-20, 50))       # kapanış segmenti (0,100)-(0,0)
P = [r(q[:2]) for q in n.get_points("xyseb")]; ok(P[3] == (-20, 100) and P[0] == (-20, 0), f"kapanış segmenti (sarmalı) doğru {P}")
# yaylı polilinde bulge korunmalı
clear(); bl = msp.add_lwpolyline([(0, 0, 0, 0, 0.5), (100, 0, 0, 0, 0), (100, 50, 0, 0, 0)], format="xyseb"); ed.set_selection([bl])
g = ed.get_grips(); n = apply_grip([x for x in g if x.kind == "vertex" and x.idx == 1][0], (120, 10))
ok(abs(n.get_points("xyseb")[0][4] - 0.5) < 1e-9, f"bulge korundu; yaylı segmentte orta tutamak yok ({sum(1 for x in g if x.kind=='seg')} seg tutamağı)")

# --- daire
clear(); c = ed.create("circle", c=(50, 50), r=20); ed.set_selection([c]); g = ed.get_grips()
ok(len(g) == 5, "daire: merkez + 4 çeyrek")
n = apply_grip([x for x in g if x.kind == "radius"][0], (50 + 35, 50)); ok(abs(n.dxf.radius - 35) < 1e-9, "çeyrek tutamağı yarıçapı değiştirdi")
n = apply_grip([x for x in g if x.kind == "move"][0], (80, 90)); ok(r((n.dxf.center.x, n.dxf.center.y)) == (80, 90) and abs(n.dxf.radius - 20) < 1e-9, "merkez tutamağı daireyi taşıdı")
click((70, 50)); w._submitted("12.5"); ok(abs(list(msp)[0].dxf.radius - 12.5) < 1e-9, "yarıçap tutamağında sayı yazınca yarıçap oldu")

# --- yay
clear(); a = ed.create("arc", c=(0, 0), r=50, a0=0, a1=90); ed.set_selection([a]); g = ed.get_grips()
ok(len(g) == 4, "yay: merkez + başlangıç + bitiş + orta")
mid = [x for x in g if x.kind == "arc_pt" and x.idx == 2][0]; ok(r(mid.pt) == (round(50 * math.cos(math.pi / 4), 3), round(50 * math.sin(math.pi / 4), 3)), "orta tutamak yayın ortasında")
n = apply_grip(mid, (80, 80))      # uçlar sabit (50,0)-(0,50); yeni orta nokta dışarıda → daha büyük yarıçap
ok(abs(math.dist((n.dxf.center.x, n.dxf.center.y), (50, 0)) - n.dxf.radius) < 1e-6 and abs(math.dist((n.dxf.center.x, n.dxf.center.y), (80, 80)) - n.dxf.radius) < 1e-6, "orta tutamak: yay 3 noktadan geçiyor")
n = apply_grip([x for x in g if x.kind == "arc_pt" and x.idx == 1][0], (0, 30))
ok(abs(math.dist((n.dxf.center.x, n.dxf.center.y), (0, 30)) - n.dxf.radius) < 1e-6 and abs(math.dist((n.dxf.center.x, n.dxf.center.y), (50, 0)) - n.dxf.radius) < 1e-6, "bitiş tutamağı: yeni uç yayın üstünde, başlangıç sabit")

# --- metin / blok / çok nesne
clear(); t = msp.add_text("Merhaba", height=5, dxfattribs={"insert": (10, 10)}); ed.set_selection([t]); g = ed.get_grips()
ok(len(g) == 1 and g[0].kind == "move", "metin: 1 taşıma tutamağı")
n = apply_grip(g[0], (40, 60)); ok(r((n.dxf.insert.x, n.dxf.insert.y)) == (40, 60), "metin taşındı")
clear()
for i in range(120): ed.create("line", a=(i, 0), b=(i, 10))
ed.set_selection(list(msp)); ok(ed.get_grips() == [], "100'den fazla nesne seçiliyse tutamak yok")
ed.set_selection(list(msp)[:3]); ok(len(ed.get_grips()) == 9, "3 çizgi → 9 tutamak")
ed.set_selection([]); ok(ed.get_grips() == [], "seçim boşken tutamak yok")
# --- araç aktifken tutamaklara tıklamak araç noktası olur (grip değil)
clear(); ln = ed.create("line", a=(0, 0), b=(100, 0)); ed.set_selection([ln]); w._submitted("l"); click((100, 0))
ok(type(ed.tool).__name__ == "LineTool" and ed.tool.pts == [(100.0, 0.0)] or len(ed.tool.pts) == 1, "araç sürerken tutamak devreye girmez")
ed.cancel()
# --- görsel
clear(); ed.create("line", a=(0, 0), b=(300, 0)); ed.create("circle", c=(150, 100), r=40); ed.create("pline", pts=[(0, 200), (100, 200), (100, 260)], close=False)
ed.set_selection(list(msp)); v.invalidate(); v.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, scr((300, 0)), v.viewport().mapToGlobal(scr((300, 0))), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
v.grab().save(sys.argv[1] + "/grips.png")
print("\nBAŞARISIZ:", fails)
