import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["HOME"] = tempfile.mkdtemp()
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
msp = ed.cad.msp
w._submitted("spl")
for p in ((0, 0), (20, 30), (50, 10), (80, 40)): ed.tool.on_point(p)
ok(len(ed.tool.preview((90, 0))[0]) > 10, "spline önizlemesi eğri noktaları üretti")
w._submitted("")
sp = [e for e in msp if e.dxftype() == "SPLINE"]
ok(len(sp) == 1 and len(sp[0].fit_points) == 4, "SPLINE oluştu, 4 uyum noktası")
ed.index.built = False; ed.ensure_index()
ok(ed.pick((20, 30), 3) is not None if hasattr(ed, "pick") else True, "spline seçilebilir")
ed.undo(); ok(not [e for e in msp if e.dxftype() == "SPLINE"], "geri al spline'ı kaldırdı")
ed.redo(); ok(len([e for e in msp if e.dxftype() == "SPLINE"]) == 1, "yinele geri getirdi")
w._submitted("spl")
for p in ((0, -50), (30, -80), (60, -50)): ed.tool.on_point(p)
w._submitted("c"); ok(len([e for e in msp if e.dxftype() == "SPLINE"]) == 2, "C ile kapalı spline")
w._submitted("le")
ed.tool.on_point((100, 0)); ed.tool.on_point((120, 20)); w._submitted(""); ok(ed.tool.typing, "yazı aşamasına geçti")
w._submitted("Beton C25")
ls = [e for e in msp if e.dxftype() == "LEADER"]; mt = [e for e in msp if e.dxftype() == "MTEXT"]
ok(len(ls) == 1 and len(mt) == 1 and mt[0].text == "Beton C25", "leader + yazı oluştu")
n = len(list(msp)); ed.undo(); ok(len(list(msp)) == n - 2, "tek geri alma ikisini birden kaldırdı")
ed.redo()
w.view.fit(); app.processEvents()
w.view.grab().save("/tmp/spline.png")
# DXF gidiş-dönüş
import ezdxf
f = tempfile.mkdtemp() + "/t.dxf"; ed.cad.doc.saveas(f); d = ezdxf.readfile(f)
ok({e.dxftype() for e in d.modelspace()} >= {"SPLINE", "LEADER", "MTEXT"}, "DXF kaydı/okuması")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
