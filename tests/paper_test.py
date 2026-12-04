import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["HOME"] = tempfile.mkdtemp()
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from cadapp.main_window import MainWindow
from cadapp import layouts, layoutdialog, printing
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents(); v = w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
me = w.model_editor
me.create("line", a=(0, 0), b=(100, 0)); me.create("circle", c=(50, 50), r=30)
layoutdialog.LayoutDialog.exec = lambda self: True
layoutdialog.LayoutDialog.result_values = lambda self: ("Pafta", "A3", True, None)
w._layout_new(); app.processEvents()
ed = w.editor
ok(ed is not me and ed.paper and w.tabs.tabText(w.tabs.currentIndex()) == "Pafta", "düzen editörü etkin")
doc = me.cad.doc; lo = doc.layouts.get("Pafta")
# paftada çizim
ed.create("line", a=(20, 20), b=(100, 20)); ed.create("rect" if False else "circle", c=(300, 50), r=10)
ok(len([e for e in lo if e.dxftype() in ("LINE", "CIRCLE")]) == 2, "çizim düzene (paper space) eklendi")
ok(not [e for e in me.space if e.dxftype() == "LINE" and abs(e.dxf.start.x - 20) < 1e-6], "model uzayına karışmadı")
ed.undo(); ok(len([e for e in lo if e.dxftype() == "CIRCLE"]) == 0, "paftada geri al")
ed.redo(); ok(len([e for e in lo if e.dxftype() == "CIRCLE"]) == 1, "paftada yinele")
# yazı yüksekliği kâğıt boyutunda
ok(ed.text.height < 10, f"yazı yüksekliği kâğıt için ({ed.text.height})")
# pencere ekle
nvp = len(layouts.viewports(lo))
w._submitted("pencere"); ok(type(ed.tool).__name__ == "ViewportTool", "PENCERE aracı")
ed.tool.on_point((150, 30)); ed.tool.on_point((250, 100)); w._submitted("")
vps = layouts.viewports(lo); ok(len(vps) == nvp + 1, "ikinci pencere eklendi")
vp = [e for e in lo if e.dxftype() == "VIEWPORT" and e.dxf.id != 1][-1]
ok(vp.dxf.id > 2 and abs(vp.dxf.width - 100) < 1e-6, f"pencere boyutu/id ({vp.dxf.id})")
v.grab(); ok(v.layout_name == "Pafta", "görünüm düzende")
# ölçek değiştir
w._submitted("vps"); ed.tool.on_point((150.2, 65)); ok(ed.tool.vp is not None, "pencere seçildi")
w._submitted("0.5")
vp = [e for e in lo if e.dxftype() == "VIEWPORT" and e.dxf.id > 2][-1]
ok(abs(vp.dxf.view_height - vp.dxf.height * 0.5) < 1e-6, "ölçek uygulandı")
ed.undo(); vp = [e for e in lo if e.dxftype() == "VIEWPORT" and e.dxf.id > 2][-1]
ok(abs(vp.dxf.view_height - vp.dxf.height * 0.5) > 1e-6, "ölçek geri alındı")
# pencere taşı + tutamak
ed.set_selection([vp]); gr = ed.get_grips(); ok(len(gr) == 5, f"pencere tutamakları ({len(gr)})")
from cadapp import grips as G
c = [g for g in gr if g.kind == "vp_corner"][2]
n = G.apply_grip(c, (c.pt[0] + 20, c.pt[1] + 10)); ok(n is not None and n.dxf.width > vp.dxf.width, "köşe tutamağı boyutu değiştirdi")
cx0 = vp.dxf.center.x; ed.start_tool("move"); ed.tool.on_point((0, 0)); ed.tool.on_point((10, 0))
vp2 = [e for e in lo if e.dxftype() == "VIEWPORT" and e.dxf.id > 2][-1]
ok(abs(vp2.dxf.center.x - cx0 - 10) < 1e-6, "pencere taşındı")
# yazdırma sahnesi pencere + paper çizimini içerir
ps = printing.PrintScene(doc, None, True, layout=lo); ok(len(ps.items) > 8, f"baskı sahnesi ({len(ps.items)})")
# model sekmesine dön: editör modele döner
w.tabs.setCurrentIndex(0); app.processEvents()
ok(w.editor is me and v.layout_name is None, "Model sekmesi model editörünü etkinleştirdi")
# --- düzen işlemleri geri alınabilir
me.undo(); app.processEvents()
ok("Pafta" not in doc.layouts.names_in_taborder(), "düzen oluşturma geri alındı")
me.redo(); app.processEvents()
ok("Pafta" in doc.layouts.names_in_taborder(), "düzen oluşturma yinelendi")
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
w._layout_delete("Pafta"); ok("Pafta" not in doc.layouts.names_in_taborder(), "silindi")
me.undo(); app.processEvents()
ok("Pafta" in doc.layouts.names_in_taborder() and len(layouts.viewports(doc.layouts.get("Pafta"))) >= 1, "silme geri alındı (pencere dahil)")
QInputDialog.getText = staticmethod(lambda *a, **k: ("Yeni Ad", True))
w._layout_rename("Pafta"); ok("Yeni Ad" in doc.layouts.names_in_taborder(), "yeniden adlandırıldı")
me.undo(); ok("Pafta" in doc.layouts.names_in_taborder(), "ad geri alındı")
layoutdialog.LayoutDialog.result_values = lambda self: ("Pafta", "A4", False, None)
w._layout_setup("Pafta"); ok(layouts.paper_info(doc.layouts.get("Pafta"))["page"] == (210, 297), "sayfa ayarı A4 dikey")
me.undo(); ok(layouts.paper_info(doc.layouts.get("Pafta"))["page"] == (420, 297), "sayfa ayarı geri alındı")
import ezdxf
f = tempfile.mkdtemp() + "/t.dxf"; doc.saveas(f); d = ezdxf.readfile(f)
ok(len([e for e in d.layouts.get("Pafta") if e.dxftype() == "VIEWPORT"]) >= 2, "DXF gidiş-dönüş")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
