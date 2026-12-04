"""Köşe yuvarla, pah, dizi, kopar, birleştir, özellik aktar."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp = w.editor, w.cad.msp
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def clear():
    ed.erase(list(msp)); ed._undo.clear(); ed._redo.clear()
def ents(t): return [e for e in msp if e.dxftype() == t]
def near(a, b, t=1e-6): return abs(a - b) < t
ed.scale = 1.0

# --- fillet yarıçap 0: köşeye uzat/buda
ed.create("line", a=(0, 0), b=(8, 0)); ed.create("line", a=(10, 2), b=(10, 10))     # köşe (10,0), biri kısa
say("f", "5,0", "10,6")
L = sorted(ents("LINE"), key=lambda e: e.dxf.start.x)
pts = sorted([(round(e.dxf.start.x, 6), round(e.dxf.start.y, 6), round(e.dxf.end.x, 6), round(e.dxf.end.y, 6)) for e in L])
ok(any(abs(p[0] - 10) < 1e-6 and abs(p[1]) < 1e-6 for p in [(a[0], a[1]) for a in pts] + [(a[2], a[3]) for a in pts]) and not ents("ARC"), f"R=0: köşe birleşti {pts}")
ed.undo(); ok(len(ents("LINE")) == 2, "geri al")
# --- fillet yarıçap 2
say("f", "2"); ed.end_tool(); say("f")
ed.fillet_r = 2.0
ed.create("line", a=(20, 0), b=(30, 0)); ed.create("line", a=(30, 0), b=(30, 10))
n0 = len(ents("LINE"))
say("f", "22,0", "30,8")
arcs = ents("ARC"); ok(len(arcs) == 1, f"yay oluştu ({len(arcs)})")
if arcs:
    a = arcs[0]; ok(near(a.dxf.radius, 2) and near(a.dxf.center.x, 28) and near(a.dxf.center.y, 2), f"merkez ({a.dxf.center.x:.3f},{a.dxf.center.y:.3f}) r={a.dxf.radius}")
    ok(near((a.dxf.end_angle - a.dxf.start_angle) % 360, 90, 1e-4), f"yay 90° ({a.dxf.start_angle:.1f}→{a.dxf.end_angle:.1f})")
ed.undo(); ok(not ents("ARC") and len(ents("LINE")) == n0, "geri al: yay ve doğrular eski")
# --- chamfer
say("cha", "d3,2"); ok(ed.chamfer == (3.0, 2.0), "D3,2 ile mesafeler"); ed.end_tool()
ed.chamfer = (3, 2); say("cha", "25,0", "30,5")
ch = [e for e in ents("LINE") if abs(e.dxf.start.x - 27) < 1e-6 or abs(e.dxf.end.x - 27) < 1e-6]
ok(any({(round(e.dxf.start.x, 3), round(e.dxf.start.y, 3), round(e.dxf.end.x, 3), round(e.dxf.end.y, 3)) for e in [e]} and ((near(e.dxf.start.x, 27) and near(e.dxf.end.x, 30) and near(e.dxf.end.y, 2)) or (near(e.dxf.end.x, 27) and near(e.dxf.start.x, 30) and near(e.dxf.start.y, 2))) for e in ents("LINE")), "pah çizgisi (27,0)-(30,2)")
ed.undo()
# --- array rect
clear()
ed.create("circle", c=(0, 0), r=1); ed.set_selection(list(msp)); say("ar", "r", "2", "3", "10", "20")
ok(len(ents("CIRCLE")) == 6, f"2x3 = 6 daire ({len(ents('CIRCLE'))})")
xs = sorted({(round(e.dxf.center.x), round(e.dxf.center.y)) for e in ents("CIRCLE")}); ok(xs == [(0, 0), (0, 10), (20, 0), (20, 10), (40, 0), (40, 10)] or xs == sorted([(0, 0), (20, 0), (40, 0), (0, 10), (20, 10), (40, 10)]), f"konumlar {xs}")
ed.undo(); ok(len(ents("CIRCLE")) == 1, "geri al tek işlem")
# polar
ed.set_selection(list(msp)); ed.clear_selection(); ed.set_selection([ents("CIRCLE")[0]]); ed.undo() if False else None
msp_c = ents("CIRCLE")[0]; ed.set_selection([msp_c]); say("ar", "p", "10,0", "4", "360", "e")
cs = sorted((round(e.dxf.center.x, 3), round(e.dxf.center.y, 3)) for e in ents("CIRCLE")); ok(len(cs) == 4, f"polar 4 eleman {cs}")
ed.undo()
# --- break
clear()
ed.create("line", a=(0, 0), b=(10, 0))
say("br", "3,0", "6,0"); L = sorted(ents("LINE"), key=lambda e: e.dxf.start.x)
ok(len(L) == 2 and near(L[0].dxf.end.x, 3) and near(L[1].dxf.start.x, 6), "çizgi iki parçaya koparıldı (3–6 arası boşluk)")
ed.undo()
say("br", "4,0", ""); L = sorted(ents("LINE"), key=lambda e: e.dxf.start.x); ok(len(L) == 2 and near(L[0].dxf.end.x, 4) and near(L[1].dxf.start.x, 4), "tek noktada kopar")
ed.undo()
clear()
ed.create("circle", c=(0, 0), r=5); say("br", "5,0", "0,5"); A = ents("ARC")
ok(len(A) == 1 and near(A[0].dxf.start_angle, 90) and near(A[0].dxf.end_angle, 0), f"daire→yay {A[0].dxf.start_angle:.0f}→{A[0].dxf.end_angle:.0f}" if A else "daire yay olmadı")
ed.undo()
# --- join
clear()
ed.create("line", a=(0, 0), b=(5, 0)); ed.create("line", a=(5, 0), b=(10, 0)); ed.set_selection(list(msp)); say("j")
ok(len(msp) == 1 and msp[0].dxftype() == "LINE" and near(abs(msp[0].dxf.end.x - msp[0].dxf.start.x), 10), "eş doğrultulu doğrular tek doğru")
ed.undo()
clear()
ed.create("line", a=(0, 0), b=(5, 0)); ed.create("line", a=(5, 5), b=(5, 0)); ed.create("arc", c=(0, 5), r=5, a0=270, a1=0)
ed.set_selection(list(msp)); say("j")
P = ents("LWPOLYLINE"); ok(len(msp) == 1 and len(P) == 1, f"doğru+doğru+yay → polilin ({len(msp)} nesne)")
if P: ok(len(P[0].get_points()) == 4 or len(P[0].get_points()) == 3, f"köşe sayısı {len(P[0].get_points())}, kapalı={P[0].closed}")
ed.undo(); ok(len(msp) == 3, "geri al")
# --- matchprop
clear()
ed.cur_color = ("aci", 1); ed.cur_linetype = "BYLAYER"; ed.create("line", a=(0, 0), b=(10, 0)); ed.cur_color = ("aci", 256)
ed.create("line", a=(0, 5), b=(10, 5)); src = [e for e in ents("LINE") if e.dxf.start.y == 0][0]; src.dxf.lineweight = 50
say("ma", "5,0", "5,5"); dst = [e for e in ents("LINE") if abs(e.dxf.start.y - 5) < 1e-6][0]
ok(dst.dxf.color == 1 and dst.dxf.lineweight == 50, f"özellikler aktarıldı: renk={dst.dxf.color} kalınlık={dst.dxf.lineweight}")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
