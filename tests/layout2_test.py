import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["HOME"] = tempfile.mkdtemp()
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
from PySide6.QtCore import QPoint
from cadapp.main_window import MainWindow
from cadapp import layouts, layoutdialog, printing
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed, v = w.editor, w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ed.create("line", a=(0, 0), b=(100, 0)); ed.create("circle", c=(50, 50), r=30)
ok(w.tabs.isVisible() and w.tabs.tabText(w.tabs.count() - 1) == "+", "sekmeler görünür, sonda + var")
# yeni düzen (pencere diyaloğu yerine sahte)
layoutdialog.LayoutDialog.exec = lambda self: True
layoutdialog.LayoutDialog.result_values = lambda self: ("Pafta1", "A3", True, None)
w._layout_new(); app.processEvents()
names = list(ed.cad.doc.layouts.names_in_taborder())
ok("Pafta1" in names and w.tabs.tabText(w.tabs.currentIndex()) == "Pafta1", f"yeni düzen oluştu ve açıldı {names}")
lo = ed.cad.doc.layouts.get("Pafta1"); info = layouts.paper_info(lo)
ok(info["page"] == (420, 297) and abs(info["k"] - 1) < 1e-9, f"kâğıt A3 yatay {info['page']}")
ok(len(layouts.viewports(lo)) == 1, "bir pencere var")
v.grab()
ok(v.scene().itemsBoundingRect().width() > 400, "düzen sahnesinde model çizimi var")
ps = printing.PrintScene(ed.cad.doc, None, True, layout=lo)
ok(len(ps.items) > 5, f"baskı sahnesinde pencere içeriği var ({len(ps.items)})")
# sayfa ayarı: A4 dikey, 1:2
layoutdialog.LayoutDialog.result_values = lambda self: ("Pafta1", "A4", False, 0.5)
w._layout_setup("Pafta1"); lo = ed.cad.doc.layouts.get("Pafta1")
ok(layouts.paper_info(lo)["page"] == (210, 297), f"A4 dikey {layouts.paper_info(lo)['page']}")
vp = layouts.viewports(lo); ok(len(vp) == 1 and abs(vp[0][2] - 2.0) < 1e-6, f"ölçek uygulandı k={vp[0][2] if vp else None}")
# yeniden adlandır / sil
QInputDialog.getText = staticmethod(lambda *a, **k: ("Kat Plani", True))
w._layout_rename("Pafta1"); ok("Kat Plani" in ed.cad.doc.layouts.names_in_taborder(), "yeniden adlandırıldı")
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
w._layout_delete("Kat Plani"); ok("Kat Plani" not in ed.cad.doc.layouts.names_in_taborder(), "silindi")
ok(w.tabs.tabText(w.tabs.currentIndex()) == "Model", "model sekmesine döndü")
# DXF gidiş-dönüş
layoutdialog.LayoutDialog.result_values = lambda self: ("Son", "A2", True, None)
w._layout_new()
import ezdxf
f = tempfile.mkdtemp() + "/t.dxf"; ed.cad.doc.saveas(f); d = ezdxf.readfile(f)
ok("Son" in d.layouts.names() and len(layouts.viewports(d.layouts.get("Son"))) == 1, "DXF kaydı: düzen + pencere")
v.grab().save("/tmp/lay2.png")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
