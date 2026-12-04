"""Çokgen, elips, nokta, tarama."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp = w.editor, w.cad.msp
ed.scale = 1.0
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def ents(t): return [e for e in msp if e.dxftype() == t]
ed.dialogRequested.disconnect(); ed.dialogRequested.connect(lambda k: None)       # diyalog açma

say("pol", "5", "0,0", "10,0"); P = ents("LWPOLYLINE")
ok(len(P) == 1 and len(P[0].get_points()) == 5 and P[0].closed, "beşgen (5 köşe, kapalı)")
pts = [(x, y) for x, y, *_ in P[0].get_points()]; ok(all(abs(math.hypot(x, y) - 10) < 1e-6 for x, y in pts), "köşeler r=10 çemberinde (içten)")
ed.undo()
say("pol", "0,0", "c", "10"); P = ents("LWPOLYLINE"); pts = [(x, y) for x, y, *_ in P[0].get_points()]
ok(len(pts) == 5 and abs(min(math.hypot((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(pts, pts[1:] + pts[:1])) - 10) < 1e-6, "dıştan: kenar ortası uzaklığı = 10")
ed.undo()
say("el", "-10,0", "10,0", "5"); E = ents("ELLIPSE")
ok(len(E) == 1 and abs(E[0].dxf.ratio - 0.5) < 1e-9 and abs(E[0].dxf.major_axis.x - 10) < 1e-9, "elips ratio 0.5, büyük eksen 10")
ed.undo(); say("el", "-10,0", "10,0", "20"); E = ents("ELLIPSE")
ok(abs(E[0].dxf.ratio - 0.5) < 1e-9 and abs(E[0].dxf.major_axis.y - 20) < 1e-9, "diğer eksen uzunsa eksenler yer değiştirir")
ed.undo()
say("po", "3,4", "5,6", ""); ok(len(ents("POINT")) == 2, "iki nokta")
ed.undo(); ed.undo()
# tarama
ed.create("pline", pts=[(0, 0), (100, 0), (100, 100), (0, 100)], close=True)
ed.create("circle", c=(50, 50), r=20)
ed.hatch.update(name="ANSI31", scale=2.0, angle=0.0)
say("h", "10,10"); H = ents("HATCH")
ok(len(H) == 1 and H[0].dxf.pattern_name == "ANSI31", "tarama oluştu")
if H:
    ok(len(H[0].paths) == 2, f"ada (daire) delik olarak alındı ({len(H[0].paths)} yol)")
ed.end_tool() if ed.tool else None
ed.undo(); ok(not ents("HATCH"), "geri al")
say("h", "50,50"); H = ents("HATCH"); ok(len(H) == 1 and len(H[0].paths) == 1, "dairenin içi: tek yol")
ed.end_tool()
say("h", "500,500"); ok(len(ents("HATCH")) == 1, "alan dışı: tarama yok"); ed.end_tool()
# solid
ed.undo(); ed.hatch["name"] = "SOLID"; say("h", "10,10"); ok(ents("HATCH") and ents("HATCH")[0].dxf.solid_fill == 1, "SOLID dolgu")
# nesne seç modu
ed.end_tool(); ed.undo(); ed.hatch["name"] = "ANSI31"; say("h", "n", "50,70")
ok(len(ents("HATCH")) == 1 and len(ents("HATCH")[0].paths) == 1, "nesne seç modu (dairenin kenarı)")
ed.end_tool()
# DXF'e kaydet/yükle
import tempfile, ezdxf
f = os.path.join(tempfile.mkdtemp(), "h.dxf"); w.cad.save_dxf(f); d2 = ezdxf.readfile(f); ok(any(e.dxftype() == "HATCH" for e in d2.modelspace()), "DXF'e yazıldı")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
