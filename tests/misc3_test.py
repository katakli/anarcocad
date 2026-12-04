import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["HOME"] = tempfile.mkdtemp()
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.options import OptionsDialog
from cadapp import layouts, printing
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed, v = w.editor, w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
doc = ed.cad.doc
# --- ATTSYNC
blk = doc.blocks.new("ODA")
blk.add_attdef("NO", (0, 0), text="1", height=2.5)
msp = ed.cad.msp
a = msp.add_blockref("ODA", (0, 0)); a.add_auto_attribs({"NO": "101"})
b = msp.add_blockref("ODA", (50, 0)); b.add_auto_attribs({"NO": "202"})
blk.add_attdef("ALAN", (0, -5), text="0 m2", height=2.5)           # bloğa yeni nitelik tanımı eklendi
ed.index.built = False
w._submitted("attsync"); ed.tool.on_point((0.1, 0.1)) if False else None
ed.set_selection([a]); ed.end_tool(); ed.start_tool("attsync")
ins = [e for e in msp if e.dxftype() == "INSERT"]
tags = [{x.dxf.tag: x.dxf.text for x in e.attribs} for e in ins]
ok(all(set(t) == {"NO", "ALAN"} for t in tags), f"yeni nitelik eklendi {tags}")
ok(sorted(t["NO"] for t in tags) == ["101", "202"], "mevcut değerler korundu")
ok(sorted(t["ALAN"] for t in tags) == ["0 m2", "0 m2"], "yeni nitelik varsayılan değerle")
ed.undo(); ins = [e for e in msp if e.dxftype() == "INSERT"]
ok(all(len(e.attribs) == 1 for e in ins), "geri al eski nitelikleri getirdi")
# --- tarama eşiği
d = OptionsDialog(w); d.hatch.setCurrentIndex(3); d.accept()
ok(v.hatch_div == 250000, "tarama ayrıntısı uygulandı")
w2 = MainWindow(); ok(w2.view.hatch_div == 250000, "kalıcı")
# --- PSLTSCALE: çizgi tipi pencerede kâğıt boyutunda
doc.header["$LTSCALE"] = 1.0
ed.create("line", a=(0, 0), b=(1000, 0)); [setattr(e.dxf, "linetype", "DASHED") for e in msp if e.dxftype() == "LINE"]
lo = layouts.new_layout(doc, "P", "A3", True, printing.extents(ed))
k = layouts.viewports(lo)[0][2]
with layouts.psltscale(doc, k):
    ok(abs(doc.header["$LTSCALE"] - 1 / k) < 1e-9, "çizim sırasında LTSCALE 1/k")
ok(doc.header["$LTSCALE"] == 1.0, "sonra geri yüklendi")
doc.header["$PSLTSCALE"] = 0
with layouts.psltscale(doc, k): ok(doc.header["$LTSCALE"] == 1.0, "PSLTSCALE=0'da dokunmaz")
doc.header["$PSLTSCALE"] = 1
ps = printing.PrintScene(doc, None, True, layout=lo); ok(len(ps.items) > 0, "baskı sahnesi")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
