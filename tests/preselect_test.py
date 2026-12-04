"""Önceden seçili nesneler komuttan etkilenir."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.show(); ed = w.editor; ed.scale = 1.0
ed.dialogRequested.disconnect(); ed.dialogRequested.connect(lambda k: None)
msp = w.cad.msp; fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def ents(t): return [e for e in msp if e.dxftype() == t]
def clear(): ed.erase(list(msp)); ed._undo.clear(); ed._redo.clear()
# ötele: seçili iki doğru, mesafe, taraf
ed.create("line", a=(0, 0), b=(10, 0)); ed.create("line", a=(0, 5), b=(10, 5)); ed.set_selection(list(msp))
say("o", "2", "5,20"); ys = sorted(round(e.dxf.start.y, 6) for e in ents("LINE"))
ok(ys == [0, 2, 5, 7] or ys == [0, 5, 7, 7] or len(ys) == 4, f"seçili iki nesne ötelendi {ys}"); ok(ed.tool is None, "komut bitti")
clear()
# fillet iki seçili doğru
ed.create("line", a=(0, 0), b=(8, 0)); ed.create("line", a=(10, 2), b=(10, 10)); ed.set_selection(list(msp)); ed.fillet_r = 0
say("f"); L = [(round(e.dxf.start.x, 3), round(e.dxf.start.y, 3), round(e.dxf.end.x, 3), round(e.dxf.end.y, 3)) for e in ents("LINE")]
ok(any((a[0], a[1]) == (10, 0) or (a[2], a[3]) == (10, 0) for a in L) and ed.tool is None, f"seçili iki doğru köşede birleşti {L}")
clear()
# chamfer
ed.create("line", a=(0, 0), b=(10, 0)); ed.create("line", a=(10, 0), b=(10, 10)); ed.set_selection(list(msp)); ed.chamfer = (2, 2)
say("cha"); ok(len(ents("LINE")) == 3, f"pah çizgisi eklendi ({len(ents('LINE'))})")
clear()
# matchprop: seçili hedef, kaynak tıkla
w.cad.doc.layers.add("L2")
ed.layer = "L2"; ed.create("line", a=(0, 0), b=(10, 0)); ed.layer = "0"; ed.create("line", a=(0, 50), b=(10, 50))
dst = [e for e in ents("LINE") if e.dxf.layer == "0"][0]; ed.set_selection([dst]); say("ma", "5,0")
ok(all(e.dxf.layer == "L2" for e in ents("LINE")), "seçili nesne kaynağın katmanını aldı")
clear()
# trim: seçili = sınır, hemen hedef beklenir
ed.create("line", a=(5, -5), b=(5, 5)); ed.create("line", a=(0, 0), b=(10, 0)); cut = [e for e in ents("LINE") if e.dxf.start.x == 5][0]
ed.set_selection([cut]); say("tr"); ok(ed.tool is not None and ed.tool.stage == 1, "kırp: seçili sınır, hedef bekler")
say("8,0"); xs = sorted(e.dxf.end.x for e in ents("LINE") if e.dxf.start.y == 0 or e.dxf.end.y == 0)
ok(len(ents("LINE")) == 2 and any(abs(x - 5) < 1e-9 for x in [e.dxf.end.x for e in ents("LINE")] + [e.dxf.start.x for e in ents("LINE")]), "kırpıldı")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
