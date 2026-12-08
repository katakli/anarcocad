"""XREF: bağla, içerik yükle, kayıtta yalnız yol, yeniden aç, bind, ayır."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
import ezdxf
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.document import CadDocument
from cadapp import xref
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
d = tempfile.mkdtemp()
src = ezdxf.new("R2018"); src.layers.add("DUVAR", color=1)
src.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "DUVAR"}); src.modelspace().add_circle((5, 5), 2, dxfattribs={"layer": "DUVAR"})
blk = src.blocks.new("KOLON"); blk.add_line((0, 0), (1, 1)); src.modelspace().add_blockref("KOLON", (20, 0))
src.saveas(os.path.join(d, "plan.dxf"))

main_path = os.path.join(d, "ana.dxf")
ed = w.editor; cad = w.cad
cad.path = __import__("pathlib").Path(main_path)
ed.scale = 1.0
name, msg = xref.attach(ed, os.path.join(d, "plan.dxf"), (100, 50))
ok(name == "plan" and "yüklendi" in msg, f"bağlandı: {msg}")
b = cad.doc.blocks.get("plan")
ok(len(list(b)) == 3, f"xref bloğunda gösterim içeriği ({len(list(b))} nesne)")
ok(all(e.dxf.layer.startswith("plan|") for e in b), "katmanlar ad|katman")
ok("plan|DUVAR" in cad.doc.layers and cad.doc.layers.get("plan|DUVAR").dxf.flags & 16, "bağımlı katman bayrağı")
ins = [e for e in cad.msp if e.dxftype() == "INSERT"]; ok(len(ins) == 1 and tuple(ins[0].dxf.insert)[:2] == (100, 50), "INSERT eklendi")
ok(str(b.block.dxf.xref_path) == "plan.dxf", f"yol çizime göre bağıl: {b.block.dxf.xref_path}")
# kayıt: içerik dosyada olmamalı
cad.save_dxf(main_path)
ok(len(list(b)) == 3, "kayıttan sonra gösterim içeriği geri geldi")
raw = ezdxf.readfile(main_path)
ok(len(list(raw.blocks.get("plan"))) == 0 and raw.blocks.get("plan").block.is_xref, "dosyada xref bloğu boş, yalnız yol")
# yeniden aç
c2 = CadDocument.open(main_path)
msgs = xref.resolve_all(c2)
ok(len(list(c2.doc.blocks.get("plan"))) == 3 and msgs, f"açılışta yüklendi: {msgs}")
# bulunamayan
os.rename(os.path.join(d, "plan.dxf"), os.path.join(d, "plan_x.dxf"))
c3 = CadDocument.open(main_path); m3 = xref.resolve_all(c3)
ok(len(list(c3.doc.blocks.get("plan"))) == 0 and "bulunamadı" in m3[0], f"eksik dosya: {m3}")
os.rename(os.path.join(d, "plan_x.dxf"), os.path.join(d, "plan.dxf"))
# yeniden yükle
src2 = ezdxf.readfile(os.path.join(d, "plan.dxf")); src2.modelspace().add_line((0, 9), (9, 9)); src2.saveas(os.path.join(d, "plan.dxf"))
okk, m = xref.reload(ed, "plan"); ok(okk and len(list(cad.doc.blocks.get("plan"))) == 4, "yeniden yükle yeni nesneyi getirdi")
# bind
okk, m = xref.bind(ed, "plan")
ok(okk and not cad.doc.blocks.get("plan").block.is_xref and "plan$0$DUVAR" in cad.doc.layers and "plan|DUVAR" not in cad.doc.layers, "bind: sıradan blok, katman plan$0$DUVAR")
# ayır
name2, _ = xref.attach(ed, os.path.join(d, "plan.dxf"), (0, 0))
xref.detach(ed, name2)
ok(name2 not in cad.doc.blocks and not [e for e in cad.msp if e.dxftype() == "INSERT" and e.dxf.name == name2], "ayır: blok ve yerleştirmeler gitti")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
