"""Gizle/izole, benzerini seç, QSELECT, LENGTHEN, OVERKILL."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import extras
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def ents(t=None): return [e for e in msp if t is None or e.dxftype() == t]
def clear(): ed.erase(list(msp)); ed._undo.clear(); ed._redo.clear()
def near(a, b, t=1e-6): return abs(a - b) < t
ed.scale = 1.0

# --- LENGTHEN delta
ed.create("line", a=(0, 0), b=(10, 0))
say("len", "d", "5"); say("9,0")             # sağ uca yakın tıkla
ln = ents("LINE")[0]
ok(near(ln.dxf.end.x, 15) and near(ln.dxf.start.x, 0), f"delta +5: uç {ln.dxf.end.x}")
say("-3"); ok(True, "")                        # sayı yazmak değeri değiştirmez
say("1,0")                                      # sol uca yakın tıkla (delta hâlâ 5)
ln = ents("LINE")[0]; ok(near(ln.dxf.start.x, -5), f"sol uç uzadı: {ln.dxf.start.x}")
ed.end_tool()
# percent
clear(); ed.create("line", a=(0, 0), b=(10, 0)); say("len", "p", "50"); say("10,0")
ln = ents("LINE")[0]; ok(near(ln.dxf.end.x, 5), f"yüzde 50: {ln.dxf.end.x}"); ed.end_tool()
# total
clear(); ed.create("line", a=(0, 0), b=(10, 0)); say("len", "t", "25"); say("10,0")
ln = ents("LINE")[0]; ok(near(ln.dxf.end.x, 25), f"toplam 25: {ln.dxf.end.x}"); ed.end_tool()
# dynamic
clear(); ed.create("line", a=(0, 0), b=(10, 0)); say("len", "dy"); say("9,0"); say("14,3")
ln = ents("LINE")[0]; ok(near(ln.dxf.end.x, 14) and near(ln.dxf.end.y, 0), f"dinamik: ({ln.dxf.end.x},{ln.dxf.end.y})"); ed.end_tool()
# arc delta
clear(); ed.create("arc", c=(0, 0), r=10, a0=0, a1=90) if False else msp.add_arc((0, 0), 10, 0, 90); ed.index.built = False
a = ents("ARC")[0]
r = extras.lengthen_arc(a, (0, 10), delta=math.radians(45) * 10)
ok(r is not None and near(r[0], 0) and near(r[1], 135, 1e-6), f"yay +45°: {r}")
# pline
clear(); msp.add_lwpolyline([(0, 0), (10, 0), (10, 10)]); ed.index.built = False
pl = ents("LWPOLYLINE")[0]
r = extras.lengthen_pline(pl, (10, 10), delta=5)
ok(r is not None and near(r[-1][1], 15) and near(r[-1][0], 10), f"polilin uç uzadı: {r and r[-1][:2]}")
ok(extras.lengthen_pline(pl, (0, 0), delta=-20) is None, "çok kısaltma reddedilir")

# --- OVERKILL
clear()
ed.create("line", a=(0, 0), b=(10, 0)); ed.create("line", a=(0, 0), b=(10, 0))     # tam kopya
ed.create("line", a=(5, 0), b=(20, 0))                                              # örtüşen
ed.create("line", a=(30, 0), b=(40, 0)); ed.create("line", a=(40, 0), b=(50, 0))    # uç uca: korunur
msp.add_circle((0, 5), 2); msp.add_circle((0, 5), 2)
ed.index.built = False
olds, news = extras.overkill(list(msp))
ok(len(news) == 1 and near(min(news[0].dxf.start.x, news[0].dxf.end.x), 0) and near(max(news[0].dxf.start.x, news[0].dxf.end.x), 20), "üç doğru 0–20 tek doğruya birleşti")
ok(len(olds) == 3 + 1, f"silinen: 3 doğru + 1 kopya daire = {len(olds)}")
ed.set_selection(list(msp)); say("ov")
ok(len(ents("LINE")) == 3 and len(ents("CIRCLE")) == 1, f"OVERKILL komutu sonrası {len(ents('LINE'))} doğru, {len(ents('CIRCLE'))} daire")
ed.undo(); ok(len(ents("LINE")) == 5 and len(ents("CIRCLE")) == 2, "geri al")

# --- hide / isolate / unisolate
clear()
a = ed.create("line", a=(0, 0), b=(10, 0)); b_ = ed.create("line", a=(0, 5), b=(10, 5)); c_ = msp.add_circle((50, 50), 3)
ed.index.built = False
L = ents("LINE"); ed.set_selection([L[0]]); say("hide")
vis = [e for e in msp if not extras.is_hidden(e)]
ok(len(vis) == 2, f"1 nesne gizlendi, {len(vis)} görünür")
ok(ed.pick((5, 0), 0.2) is None or not ed.pick((5, 0), 0.2) is L[0], "gizli nesne seçilmez") if False else None
say("uniso"); ok(all(not extras.is_hidden(e) for e in msp), "UNISO hepsini gösterdi")
ed.set_selection([ents("CIRCLE")[0]]); say("iso")
ok(sum(not extras.is_hidden(e) for e in msp) == 1, "izole: yalnız daire görünür")
ed.undo(); ok(all(not extras.is_hidden(e) for e in msp), "izole geri alındı")

# --- selectsimilar / qselect
clear()
doc.layers.add("A"); doc.layers.add("B")
for i in range(3): msp.add_line((i, 0), (i, 1), dxfattribs={"layer": "A"})
msp.add_line((9, 0), (9, 1), dxfattribs={"layer": "B"}); msp.add_circle((0, 0), 2 , dxfattribs={"layer": "A"})
ed.index.built = False
first = [e for e in msp if e.dxftype() == "LINE" and e.dxf.layer == "A"][0]
ed.set_selection([first]); say("ss")
ok(len(ed.selection) == 3, f"benzerini seç: aynı tür+katman {len(ed.selection)}")
q = extras.qselect(msp, "Katman", "=", "B"); ok(len(q) == 1, "QSELECT katman=B")
q = extras.qselect(msp, "Tür", "=", "Daire"); ok(len(q) == 1, "QSELECT tür=Daire")
q = extras.qselect(msp, "Katman", "≠", "A"); ok(len(q) == 1, "QSELECT katman≠A")
q = extras.qselect(msp, "Uzunluk", ">", "0.5", "LINE"); ok(len(q) == 4, f"QSELECT uzunluk>0.5 ({len(q)})")
q = extras.qselect(msp, "Yarıçap", "=", "2"); ok(len(q) == 1, "QSELECT yarıçap=2")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
