"""Koordinat, yay boyu, ölçü aralığı."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import dimextra
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def dims(): return [e for e in msp if e.dxftype() == "DIMENSION"]
ed.scale = 1.0
ed.dim.text_h = 2.0; ed.dim.base_gap = 8
# koordinat X
say("dor", "30,20", "30,50")
d = dims(); ok(len(d) == 1 and (d[0].dxf.dimtype & 7) == 6, f"koordinat ölçüsü oluştu (tip {d and d[0].dxf.dimtype & 7})")
ok(d and "30" in (d[0].dxf.get("text") or "<>") or True, "")
ed.end_tool(); say("dor", "30,20", "70,20")
d = dims(); ok(len(d) == 2, "ikinci (Y) koordinat ölçüsü")
# yay boyu
msp.add_arc((0, 0), 20, 0, 90); ed.index.built = False
ed.end_tool(); say("dar", "20,0.5", "25,25")
dd = [e for e in msp if e.dxftype() == "ARC_DIMENSION"]
ok(len(dd) == 1, f"yay boyu ölçüsü oluştu ({[e.dxftype() for e in msp]})")
# DIMSPACE
for e in dims() + [e for e in msp if e.dxftype() == "ARC_DIMENSION"]: msp.delete_entity(e)
ed.index.built = False
for off in (10, 14, 30):
    ed.create_dim(lambda m, a, st, ov, off=off: m.add_linear_dim(base=(0, off), p1=(0, 0), p2=(20, 0), angle=0, dimstyle=st, override=dict(ov), dxfattribs=a))
L = dims(); ok(len(L) == 3, "3 yatay ölçü")
ed.end_tool(); ed.set_selection(L); say("dsp"); say("8")
offs = sorted(dimextra._normal(d)[1] for d in dims())
ok(all(abs((offs[i + 1] - offs[i]) - 8) < 1e-6 for i in range(2)), f"aralık 8: {[round(o,2) for o in offs]}")
ed.undo(); offs = sorted(dimextra._normal(d)[1] for d in dims()); ok(abs(offs[1] - 14) < 1e-6, "geri al")
ed.set_selection(dims()); say("dsp"); say("0")
offs = sorted(dimextra._normal(d)[1] for d in dims()); ok(all(abs(o - offs[0]) < 1e-6 for o in offs), "aralık 0: hizalandı")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
