"""REGEN / REGENALL: komut ve kısa adlar, ekran yeniden çizimi (yakınlaştırma korunur), dizin tazeleme, otomatik DIMBREAK güncellemesi, düzen görünümü."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import dimbreak as B
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
msgs = []; ed.message.connect(msgs.append)
ed.scale = 1.0; ed.dim.scale, ed.dim.unit = 1, "mm"; ed.dim.resize(); ed.dim.tick = False; ed.assoc_on = False
say("dli", "0,0", "100,0", "50,20"); ed.end_tool()
msp.add_line((50, -5), (50, 40))
ed.set_selection(list(msp.query("DIMENSION"))); say("dimbreak", "")
d = msp.query("DIMENSION")[0]; n1 = len([v for v in d.virtual_entities() if v.dxftype() == "LINE"])
ok(B.get_break(d)["auto"] is True, "otomatik kip kaydedildi")
# dizin dışından (ör. betikle) yeni nesne: dizin bayat
late = msp.add_line((25, -5), (25, 40))
ok(ed.pick((25, 30), 1.0) is None or ed.pick((25, 30), 1.0) is not late, "REGEN öncesi: dizine girmemiş nesne seçilmiyor")
v0 = w.view.transform().m11()
items0 = len(w.view.scene().items())
say("re")
d2 = msp.query("DIMENSION")[0]
n2 = len([v for v in d2.virtual_entities() if v.dxftype() == "LINE"])
ok(n2 == n1 + 1, f"yeni kesen çizgide de kopukluk açıldı ({n1} → {n2})")
ok(ed.pick((25, 30), 1.0) is late, "REGEN sonrası yeni nesne seçilebilir")
ok(abs(w.view.transform().m11() - v0) < 1e-9, "yakınlaştırma korundu")
ok(len(w.view.scene().items()) > 0, "sahne yeniden çizildi")
ok(any("yeniden oluşturuldu" in m and "1 ölçü" in m for m in msgs), f"ileti: {msgs[-1]}")
nb = len(doc.blocks)
say("re"); ok("kopukluğu" not in msgs[-1], "değişiklik yoksa ölçüye dokunulmaz")
ok(len(doc.blocks) == nb, f"geçici blok birikmez ({nb} → {len(doc.blocks)})")
ed.undo(); ok(len([v for v in msp.query("DIMENSION")[0].virtual_entities() if v.dxftype() == "LINE"]) == n1, "kopukluk güncellemesi geri alınır")
# elle kipte silinen kesen düşer
ed.redo()
# REGENALL ve düzen görünümü
lo = doc.layouts.new("P1"); lo.page_setup(size=(297, 210), margins=(0, 0, 0, 0), units="mm"); lo.add_circle((50, 50), 20)
w._load_tabs() if hasattr(w, "_load_tabs") else None
w.view.show_layout("P1"); app.processEvents()
xf = w.view.transform().m11()
lo.add_line((0, 0), (100, 100))
say("rea")
ok(w.view.layout_name == "P1" and abs(w.view.transform().m11() - xf) < 1e-9, "düzende REGENALL: görünüm korunur")
ok(any("Tüm düzenler" in m for m in msgs), "REGENALL iletisi")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
