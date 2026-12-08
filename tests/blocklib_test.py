"""WBLOCK ve blok kitaplığı."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
import ezdxf
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import blocklib
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ed.scale = 1.0
d = tempfile.mkdtemp()
doc.layers.add("KOLON", color=3)
a = msp.add_line((100, 100), (110, 100), dxfattribs={"layer": "KOLON"}); b = msp.add_circle((105, 105), 3, dxfattribs={"layer": "KOLON"})
n = blocklib.write_wblock(doc, [a, b], (100, 100), os.path.join(d, "kolon.dxf"))
r = ezdxf.readfile(os.path.join(d, "kolon.dxf"))
L = list(r.modelspace())
ok(n == 2 and len(L) == 2, "iki nesne yazıldı")
ok(abs([e for e in L if e.dxftype() == "LINE"][0].dxf.start.x) < 1e-9 and abs([e for e in L if e.dxftype() == "CIRCLE"][0].dxf.center.x - 5) < 1e-9, "taban noktası orijine kaydı")
ok("KOLON" in r.layers, "katman da taşındı")
# aracı: seç + taban + (diyalog yerine doğrudan)
sub = os.path.join(d, "alt"); os.makedirs(sub)
import shutil; shutil.copy(os.path.join(d, "kolon.dxf"), os.path.join(sub, "kapi.dxf")); shutil.copy(os.path.join(d, "kolon.dxf"), os.path.join(d, "pencere.dxf"))
ok([p.name for p in blocklib.scan_library(d)] == ["kapi.dxf", "kolon.dxf", "pencere.dxf"] or len(blocklib.scan_library(d)) == 3, "klasör tarandı (alt klasör dahil)")
ok(len(blocklib.scan_library(d, "pen")) == 1, "arama süzgeci")
name = blocklib.define_block_from_file(doc, os.path.join(d, "kolon.dxf"))
ok(name == "kolon" and name in doc.blocks and len(list(doc.blocks.get(name))) == 2, "dosyadan blok tanımlandı")
ok(blocklib.define_block_from_file(doc, os.path.join(d, "kolon.dxf")) == "kolon", "aynı ad: yeniden kullanıldı")
ed.start_tool("insert"); ed.tool.on_text("kolon"); ed.tool.on_point((0, 0))
ok([e for e in msp if e.dxftype() == "INSERT" and e.dxf.name == "kolon"], "kitaplık bloğu çizime eklendi")
# wblock aracı
ed.dialogRequested.disconnect(); ed.end_tool(); ed.set_selection([a]); ed.start_tool("wblock"); ed.tool.on_point((100, 100))
ok(ed.pending and ed.pending[0] == "wblock", "WBLOCK araç, diyalog için veriyi hazırladı")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
