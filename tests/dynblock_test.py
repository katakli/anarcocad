"""Dinamik blok kopyaları (*U + AcDbBlockRepBTag): etkin ad, EATTEXT sayımı, benzerini seç, hızlı seç, REFEDIT iletisi."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import blockname, tablo, extras, refedit
app = QApplication([]); w = MainWindow(); w.resize(800, 500); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
orig = doc.blocks.new("KOT-PLAN"); orig.add_circle((0, 0), 1)
if "AcDbBlockRepBTag" not in doc.appids: doc.appids.new("AcDbBlockRepBTag")
def dyncopy():
    u = doc.blocks.new_anonymous_block("U"); u.add_circle((0, 0), 2)
    u.block_record.set_xdata("AcDbBlockRepBTag", [(1070, 1), (1005, orig.block_record.dxf.handle)])
    return u.name
u1, u2 = dyncopy(), dyncopy()
a = msp.add_blockref(u1, (0, 0)); b = msp.add_blockref(u2, (10, 0)); c = msp.add_blockref("KOT-PLAN", (20, 0))
other = doc.blocks.new("KAPI"); d = msp.add_blockref("KAPI", (30, 0))
ok(blockname.effective_name(a) == "KOT-PLAN" and blockname.effective_name(c) == "KOT-PLAN", "etkin ad")
ok(blockname.is_dynamic_copy(a) and not blockname.is_dynamic_copy(c), "dinamik kopya tanınır")
h, rows = tablo.extract(doc, msp)
ok(["KOT-PLAN", 3.0] in [r[:2] for r in rows] and ["KAPI", 1.0] in [r[:2] for r in rows], f"EATTEXT: {rows}")
ed.index.built = False
sim = extras.similar_to(msp, [a], ed._selectable)
ok(set(map(id, sim)) == {id(a), id(b), id(c)}, "benzerini seç: aynı asıl ad, KAPI hariç")
q = extras.qselect(msp, "Blok adı", "=", "kot-plan")
ok(len(q) == 3, "hızlı seç: Blok adı = KOT-PLAN")
okk, msg = refedit.start(ed, a)
ok(not okk and "KOT-PLAN" in msg and "dinamik" in msg, f"REFEDIT açıklayıcı ret: {msg}")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
