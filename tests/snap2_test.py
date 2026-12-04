import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["HOME"] = tempfile.mkdtemp()
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import snapmarks
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ok({"uzantı", "paralel"} <= set(w.snap_acts), "menüde uzantı ve paralel var")
ed.create("line", a=(0, 0), b=(100, 0)); ed.create("line", a=(50, 40), b=(80, 70)); ed.index.built = False
ed.snap_kinds = {"uzantı"}
ed.start_tool("line"); ed.tool.pts = [(0, 100)]
ed.snap((100.5, 0.3), 3); ok(len(ed.acq_ext) == 1, "uç noktası edinildi")
r = ed.snap((130, 0.8), 3)
ok(ed.snap_hit and ed.snap_hit[2] == "uzantı" and abs(r[0] - 130) < 1e-6 and abs(r[1]) < 1e-6, f"uzantı üzerinde {r}")
ok(ed.snap_guide is not None, "kılavuz çizgisi var")
r = ed.snap((60, -0.8), 3); ok(not (ed.snap_hit and ed.snap_hit[2] == "uzantı" and r[0] < 100), "doğrunun arkasında uzantı yok")
ed.snap((80.2, 70.1), 3); ed.snap((100.2, 0.1), 3)           # iki uç edinildi: (80,70) yönü (1,1), (100,0) yönü (1,0)
ed.clear_acquired(); ok(not ed.acq_ext, "temizlendi")
# paralel
ed.snap_kinds = {"paralel"}
ed.snap((65, 55.2), 3); ok(ed.acq_par is not None, "doğru edinildi")
r = ed.snap((140, 100.5), 3)            # son nokta (0,100), yön (1,1) → (140, 240)? ters yön: (0,100)+t(1,1)
print(r, ed.snap_hit)
r = ed.snap((30, 129.5), 3)
ok(ed.snap_hit and ed.snap_hit[2] == "paralel" and abs(r[1] - r[0] - 100) < 1e-6 and abs(r[0] - 30) < 1, f"paralel (son noktadan 45°) {r}")
ed.end_tool(); ok(ed.acq_par is None and not ed.acq_ext, "araç bitince temizlendi")
ed.start_tool("line"); ed.tool.pts = [(0, 100)]; ed.handle_text("EXT"); ok(ed.snap_override == {"uzantı"}, "EXT komutu")
v = w.view; v.fit(); app.processEvents(); v.grab()
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
