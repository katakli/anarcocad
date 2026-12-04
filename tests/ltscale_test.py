"""Nesne çizgi tipi ölçeği (ltscale) ve CELTSCALE."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
pb = w.props
pb.lts.setValue(5.0); pb._lts_picked(); ok(ed.cur_ltscale == 5.0, "seçim yokken CELTSCALE ayarlandı")
ed.create("line", a=(0, 0), b=(100, 0)); l = list(w.cad.msp)[0]
ok(l.dxf.ltscale == 5.0, "yeni nesne ltscale=5 aldı")
ed.cur_ltscale = 1.0
ed.create("line", a=(0, 10), b=(100, 10)); l2 = list(w.cad.msp)[1]; ok(l2.dxf.get("ltscale", 1.0) == 1.0, "varsayılan 1")
ed.set_selection([l2]); pb.sync(); ok(pb.lts.value() == 1.0, "seçimde değer gösterilir")
pb.lts.setValue(3.0); pb._lts_picked()
l2 = [e for e in w.cad.msp if abs(e.dxf.start.y - 10) < 1e-6][0]; ok(l2.dxf.ltscale == 3.0, "seçili nesneye uygulandı")
ed.undo(); l2 = [e for e in w.cad.msp if abs(e.dxf.start.y - 10) < 1e-6][0]; ok(l2.dxf.get("ltscale", 1.0) == 1.0, "geri al")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
