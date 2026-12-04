"""Ölçü tutamakları testi."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.grips import apply_grip, grips_for
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, msp = w.editor, w.cad.msp
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def dim(): return [e for e in msp if e.dxftype() == "DIMENSION"][-1]
def geo_bbox(e):
    from ezdxf import bbox
    return bbox.extents(e.doc.blocks.get(e.dxf.geometry))
say("dli", "0,0", "3000,0", "1500,500", "")
d = dim(); gs = grips_for(d)
ok([g.kind for g in gs] == ["dim_ext", "dim_ext", "dim_line", "dim_text"], f"lineer 4 tutamak {[g.kind for g in gs]}")
n = apply_grip(gs[1], (4000, 0)); ok(abs(n.get_measurement() - 4000) < 1e-6, f"uzantı noktası → ölçü {n.get_measurement()}")
b = geo_bbox(n); ok(abs(b.extmax.x - 4000) < 150, f"geometri yenilendi (xmax {b.extmax.x})")
n = apply_grip(gs[2], (1500, 900)); b = geo_bbox(n)
ok(abs(n.dxf.defpoint.y - 900) < 1e-6 and n.get_measurement() == 3000, f"ölçü çizgisi y=900 {n.dxf.defpoint}")
n = apply_grip(gs[3], (2500, 1500)); ok(abs(n.dxf.text_midpoint.x - 2500) < 1e-6 and abs(n.dxf.text_midpoint.y - 1500) < 1e-6, f"yazı yeri {n.dxf.text_midpoint}")
ok("*D" in n.dxf.geometry, "yeni geometri bloğu var")
# tool ile gerçek akış + geri al
ed.set_selection([d]); g = ed.get_grips()
ed.start_grip(g[1]); w.editor.handle_point((4000, 0)) if hasattr(w.editor, "handle_point") else ed.tool.on_point((4000, 0))
d2 = dim(); ok(abs(d2.get_measurement() - 4000) < 1e-6, "GripTool ile uygulandı")
ed.undo(); ok(abs(dim().get_measurement() - 3000) < 1e-6, "geri al")
ed.redo(); b = geo_bbox(dim()); ok(b.extmax.x > 3900, f"komuttan sonra eklenen ölçünün bloğu yeni geometri (xmax {b.extmax.x:.0f})"); ed.undo(); ed.redo(); ok(abs(dim().get_measurement() - 4000) < 1e-6, "yinele")
# hizalı
say("dal", "0,1000", "3000,2000", "1000,2500", "")
d = dim(); gs = grips_for(d)
n = apply_grip(gs[1], (3000, 3000)); ok(abs(n.get_measurement() - math.hypot(3000, 2000)) < 1e-6, f"hizalı uzantı {n.get_measurement():.2f}")
n = apply_grip(gs[2], (1000, 3500)); ok(n is not None, "hizalı ölçü çizgisi")
# yarıçap: yalnız yazı
ed.create("circle", c=(8000, 0), r=500); say("dra", "8500,0", "9000,300")
gs = grips_for(dim()); ok([g.kind for g in gs] == ["dim_text"], f"yarıçap tutamağı {[g.kind for g in gs]}")
n = apply_grip(gs[0], (9500, 800)); ok(n is not None and abs(n.get_measurement() - 500) < 1e-6, "yarıçap yazı taşıma")
# tüm ölçüler seçili ve tutamak sayısı
ed.set_selection(list(msp)); ok(len(ed.get_grips()) > 5, "çoklu seçimde tutamak var")
# --- yetim blok temizliği
def dblocks(): return [b.name for b in w.cad.doc.blocks if b.name.upper().startswith("*D")]
used = {e.dxf.geometry for e in msp if e.dxftype() == "DIMENSION"}
before = len(dblocks()); ok(before > len(used), f"yetim blok var ({before} blok, {len(used)} kullanımda)")
ed.set_selection([dim()]); ed.erase(list(ed.selection))
nb = w.cad.purge_dim_blocks()
used = {e.dxf.geometry for e in msp if e.dxftype() == "DIMENSION"}
ok(nb > 0 and set(dblocks()) == used, f"temizlendi ({nb} silindi, kalan {len(dblocks())} = kullanımdaki {len(used)})")
ed.undo(); ok(dim() is not None and dim().dxf.geometry in dblocks(), "temizlikten sonra geri al ölçüyü doğru geri getirir")
ed.redo(); ed.undo()
import ezdxf
w.cad.save_dxf("/tmp/dimt/p.dxf"); d3 = ezdxf.readfile("/tmp/dimt/p.dxf")
ok(all(e.dxf.geometry in d3.blocks for e in d3.modelspace() if e.dxftype() == "DIMENSION"), "kayıtlı dosyada ölçü blokları tam")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
