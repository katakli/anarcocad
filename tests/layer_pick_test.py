import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.show(); ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
w.cad.doc.layers.add("DUVAR"); w._fill_layers()
ed.create("line", a=(0, 0), b=(10, 0)); ed.create("line", a=(0, 5), b=(10, 5))
l = list(w.cad.msp)[0]; ed.set_selection([l]); ok(w.layer_box.currentText() == "0", "seçimde katman kutusu nesnenin katmanını gösterir")
w.layer_box.setCurrentText("DUVAR"); w._layer_picked("DUVAR")
ok(sorted(e.dxf.layer for e in w.cad.msp) == ["0", "DUVAR"] and ed.layer == "0", "seçili nesnenin katmanı değişti, geçerli katman aynı")
ok(w.layer_box.currentText() == "DUVAR", "kutu yeni katmanı gösteriyor")
ed.undo(); ok(all(e.dxf.layer == "0" for e in w.cad.msp), "geri al")
ed.clear_selection(); ok(w.layer_box.currentText() == "0", "seçim kalkınca geçerli katman")
w._layer_picked("DUVAR"); ok(ed.layer == "DUVAR", "seçim yokken geçerli katman değişir")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
