import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import snapmarks
from cadapp.options import OptionsDialog
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ok(set(w.snap_acts) == set(snapmarks.KINDS), "menüde tüm yakalama türleri var")
ed.create("line", a=(0, 0), b=(100, 0)); ed.create("circle", c=(50, 50), r=10)
ed.cad.msp.add_point((30, 30))
ed.index.built = False
ed.snap_kinds = set(snapmarks.KINDS); ed.osnap = True
ed.start_tool("line"); ed.tool.on_point((20, 40))
ed.set_snap_override("dik"); r = ed.snap((60, 3), 8)
ok(ed.snap_hit and ed.snap_hit[2] == "dik" and abs(r[0] - 20) < 1e-6 and abs(r[1]) < 1e-6, f"dik ayak {r} {ed.snap_hit}")
ed.set_snap_override("teğet"); r = ed.snap((58, 59), 15)
ok(ed.snap_hit and ed.snap_hit[2] == "teğet", f"teğet {r}")
ed.set_snap_override("-"); ed.snap((0.2, 0.1), 5)
ok(ed.snap_hit is None, "NONE yakalamayı kapattı")
ed.handle_text("MID")
ok(ed.snap_override == {"orta"}, f"MID komutu {ed.snap_override}")
ed.tool.on_point((50, 0)); ed.snap_override = None
ed.end_tool(); ok(ed.snap_override is None, "end_tool geçersiz kılmayı temizledi")
w._snap_all(False); ok(not ed.snap_kinds, "hiçbiri")
w._snap_all(True); ok(set(ed.snap_kinds) == set(snapmarks.KINDS), "hepsi")
d = OptionsDialog(w, "Yakalama"); d.show(); app.processEvents()
ok(set(d.kinds) == set(snapmarks.KINDS), "seçenekler penceresinde tüm türler")
w.view.grab()
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
