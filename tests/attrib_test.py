"""Blok nitelikleri: tanımlama, blok oluşturma, değerli ekleme, düzenleme, parçalama, kaydetme."""
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.attribs import AttribDialog, AttdefDialog, attdefs_of
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def of(t): return [e for e in msp if e.dxftype() == t]

# --- ATTDEF aracı
say("att"); ok(ed.tool.stage == 0 and ed.tool.text_input, "nitelik aracı etiket soruyor")
say("ODA NO"); ok(ed.tool.stage == 0, "boşluklu etiket reddedilir")
say("oda_no", "Oda numarası", "101", "100,50", "40")
a = of("ATTDEF")[0]
ok(a.dxf.tag == "ODA_NO" and a.dxf.prompt == "Oda numarası" and a.dxf.text == "101" and abs(a.dxf.height - 40) < 1e-9, f"ATTDEF: {a.dxf.tag}/{a.dxf.prompt}/{a.dxf.text}/h={a.dxf.height}")
ok(abs(a.dxf.insert.x - 100) < 1e-9, "yerleşim noktası")
say("ALAN", "", "", "100,0", ""); b = of("ATTDEF")[1]         # boş istem → etiket; boş varsayılan; Enter = yükseklik
ok(b.dxf.prompt == "ALAN" and b.dxf.text == "" and abs(b.dxf.height - 40) < 1e-9, f"boş istem etikete, yükseklik hatırlandı ({b.dxf.height})")
ed.end_tool()
ed.undo(); ok(len(of("ATTDEF")) == 1, "geri al")
ed.redo()
# --- blok oluştur (çizgi + ATTDEF'ler)
ed.create("line", a=(0, 0), b=(300, 0)); ed.create("line", a=(300, 0), b=(300, 200))
ed.set_selection(list(msp)); say("b", "0,0", "ODA")
blk = doc.blocks.get("ODA")
ok(len(msp) == 0 and sum(1 for e in blk if e.dxftype() == "ATTDEF") == 2, f"blok ATTDEF'leri içerir: {[e.dxftype() for e in blk]}")
ok([d.dxf.tag for d in attdefs_of(doc, "ODA")] == ["ODA_NO", "ALAN"], "attdefs_of")
# --- ekleme: pencere değerleri sorar
got = []; ed.dialogRequested.disconnect(); ed.dialogRequested.connect(got.append)
say("i", "ODA", "1000,1000")
ok(got == ["attribs_insert"] and ed.pending[0] == "attribs_insert" and len(of("INSERT")) == 0, f"nitelikli blokta pencere istendi: {got}")
_k, kw, defs = ed.pending; ed.pending = None
d = AttribDialog(w, "t", [(x.dxf.tag, x.dxf.get("prompt"), x.dxf.get("text", "")) for x in defs])
ok(list(d.values().items()) == [("ODA_NO", "101"), ("ALAN", "")], f"pencere varsayılanları gösterir: {d.values()}")
d.edits["ODA_NO"].setText("205"); d.edits["ALAN"].setText("18 m²"); ed.create("insert", attribs=d.values(), **kw)
i = of("INSERT")[0]
ok({a.dxf.tag: a.dxf.text for a in i.attribs} == {"ODA_NO": "205", "ALAN": "18 m²"}, f"ATTRIB'ler: {[(a.dxf.tag, a.dxf.text) for a in i.attribs]}")
ok(abs(i.attribs[0].dxf.insert.x - 1100) < 1e-6, f"ATTRIB konumu bloğa göre: {i.attribs[0].dxf.insert}")
ed.end_tool()
# --- taşı / döndür / kopyala: nitelikler eşlik eder
ed.set_selection([i]); say("m", "0,0", "500,0")
i = of("INSERT")[0]; ok(abs(i.attribs[0].dxf.insert.x - 1600) < 1e-6, "taşı: nitelik de taşındı")
ed.set_selection([i]); say("ro", "1500,1000", "90"); i = of("INSERT")[0]
ok(len(i.attribs) == 2 and abs(i.attribs[0].dxf.rotation - 90) < 1e-6, f"döndür: nitelik açısı {i.attribs[0].dxf.rotation}")
ed.undo()
# --- düzenleme (pencere mantığı): ATE ile
got.clear(); i = of("INSERT")[0]
say("ate", f"{i.dxf.insert.x + 50},{i.dxf.insert.y}")
ok(got == ["textedit_dialog"] and ed.pending.dxftype() == "INSERT", f"ATE nitelikli bloğu buldu: {got}")
ed.pending = None
w.dialogs_disabled = True
items = [(a.dxf.tag, a.dxf.tag, a.dxf.text) for a in i.attribs]; d = AttribDialog(w, "t", items); d.edits["ODA_NO"].setText("999")
n = i.copy()
for a in n.attribs:
    a.dxf.text = d.values().get(a.dxf.tag, a.dxf.text)
ed.replace([i], [n]); i = of("INSERT")[0]
ok({a.dxf.tag: a.dxf.text for a in i.attribs}["ODA_NO"] == "999", "nitelik değeri değişti")
ed.undo(); i = of("INSERT")[0]; ok({a.dxf.tag: a.dxf.text for a in i.attribs}["ODA_NO"] == "205", "değişiklik geri alınır")
# --- ATTDEF düzenleme penceresi
ad = AttdefDialog(w, doc.blocks.get("ODA").query("ATTDEF")[0]); ok(ad.tag.text() == "ODA_NO" and ad.prompt.text() == "Oda numarası", "ATTDEF penceresi")
# --- nitelikli blok yüzünden bloksuz ekleme de çalışır
doc.blocks.new("DUZ").add_line((0, 0), (10, 0)); say("i", "DUZ", "0,-500", ""); ok(len(of("INSERT")) == 2 and got[-1] != "attribs_insert", "nitelik yoksa pencere açılmaz")
# --- parçala: nitelikler TEXT'e döner
ed.set_selection([i]); say("x")
txt = of("TEXT")
ok(len(txt) == 2 and sorted(t.dxf.text for t in txt) == ["18 m²", "205"] and not any(e.dxftype() == "INSERT" and e is i for e in msp), f"parçala: nitelikler yazıya döndü {[t.dxf.text for t in txt]}")
ok(abs(txt[0].dxf.height - 40) < 1e-9, "yazı yüksekliği korundu")
# --- kaydet / oku
import ezdxf
out = os.path.join(tempfile.mkdtemp(), "a.dxf"); w.cad.save_dxf(out); r = ezdxf.readfile(out)
ins = [e for e in r.modelspace() if e.dxftype() == "INSERT" and e.dxf.name == "ODA"]
ok(r.blocks.get("ODA").query("ATTDEF") and (not ins or ins[0].attribs), "DXF'te ATTDEF korunur")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
