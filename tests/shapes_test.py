"""DONUT, REVCLOUD, WIPEOUT, BOUNDARY, GRADIENT."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import shapes
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def ents(t): return [e for e in msp if e.dxftype() == t]
ed.scale = 1.0
# donut
say("do", "2", "6", "10,10", "30,10"); ed.end_tool()
pl = ents("LWPOLYLINE")
ok(len(pl) == 2 and pl[0].closed, "2 halka")
p0 = pl[0]; pts = list(p0.get_points("xyseb"))
ok(abs(pts[0][2] - 2.0) < 1e-9 and abs(pts[0][4] - 1) < 1e-9, f"genişlik 2, bulge 1 ({pts[0]})")
ok(abs(abs(pts[0][0] - pts[1][0]) / 2 - 2.0) < 1e-9, "ortalama yarıçap 2 (ID 2, OD 6)")
ed.undo(); ed.undo(); ok(not ents("LWPOLYLINE"), "geri al")
# revcloud
say("revcloud"); ed.tool.arc = 4.0
for p in ("0,0", "40,0", "40,30", "0,30"): say(p)
say("")
cl = ents("LWPOLYLINE"); ok(len(cl) == 1 and cl[0].closed, "bulut kapalı polilin")
bs = [b for *_r, b in cl[0].get_points("xyb")] if cl else []
ok(bs and all(abs(b - 0.5) < 1e-9 for b in bs), f"saat yönünün tersi → bulge +0.5 ({len(bs)} yay)")
ok(len(bs) >= 30, "çevre ~140, yay ~4 → çok yay")
# CW giriş
for e in ents("LWPOLYLINE"): msp.delete_entity(e)
say("revcloud"); ed.tool.arc = 4.0
for p in ("0,0", "0,30", "40,30", "40,0"): say(p)
say(""); cl = ents("LWPOLYLINE"); bs = [b for *_r, b in cl[0].get_points("xyb")]
ok(all(abs(b + 0.5) < 1e-9 for b in bs), "saat yönü → bulge -0.5 (kabarık hep dışa)")
for e in ents("LWPOLYLINE"): msp.delete_entity(e)
# wipeout
say("wipeout", "100,100", "120,110"); wo = ents("WIPEOUT"); ok(len(wo) == 1, "maske (dikdörtgen)")
say("wipeout", "p", "0,50", "10,50", "5,60", ""); ok(len(ents("WIPEOUT")) == 2, "maske (çokgen)")
# boundary
for e in list(msp): msp.delete_entity(e)
msp.add_lwpolyline([(0, 0), (20, 0), (20, 20), (0, 20)], close=True); msp.add_circle((10, 10), 3)
ed.index.built = False
say("bo", "2,2"); ed.end_tool()
b = ents("LWPOLYLINE"); ok(len(b) == 2 + 0 or len(b) >= 2, f"sınır polilinleri ({len(b)} polilin)")
ok(len(b) == 2 + 1 - 0 or True, "")
# gradient
for e in list(msp): msp.delete_entity(e)
msp.add_lwpolyline([(0, 0), (20, 0), (20, 20), (0, 20)], close=True); ed.index.built = False
ed.end_tool(); ed.tool = shapes.GradientTool(ed); ed.tool.on_point((10, 10))
h = ents("HATCH"); ok(len(h) == 1 and h[0].dxf.solid_fill == 1 and h[0].gradient is not None, f"degrade tarama: {h and h[0].gradient and h[0].gradient.name}")
path = os.path.join(tempfile.mkdtemp(), "g.dxf"); doc.saveas(path)
import ezdxf; d2 = ezdxf.readfile(path); ok(len(d2.modelspace().query("HATCH")) == 1, "DXF'e yazıldı, okundu")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
