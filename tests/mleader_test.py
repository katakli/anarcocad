import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
ed.scale = 1.0; ed.text.height = 8.0
say("mld", "10,10", "40,40", "Beton C30")
m = [e for e in msp if e.dxftype() == "MULTILEADER"]
ok(len(m) == 1 and abs(m[0].context.char_height - 8.0) < 1e-6, f"MLEADER oluştu, yazı yüksekliği {m and m[0].context.char_height}")
ok(m and "Beton" in m[0].context.mtext.default_content, "yazı içeriği")
ed.index.built = False; ed.ensure_index()
ok(ed.pick((25, 25), 3.0) is m[0] or ed.pick((10, 10), 3.0) is m[0], "MLEADER seçilebilir")
ed.undo(); ok(not [e for e in msp if e.dxftype() == "MULTILEADER"], "geri al")
doc.mleader_styles.duplicate_entry("Standard", "BUYUK"); ed.mleader_style = "BUYUK"
doc.mleader_styles.object_dict["BUYUK"].dxf.char_height = 10.0; ed.text.height = 5.0
say("mld", "0,0", "20,20", "x"); m = [e for e in msp if e.dxftype() == "MULTILEADER"]
ok(m and abs(m[0].context.char_height - 5.0) < 1e-6, f"stil temel yüksekliğine göre ölçeklendi ({m and m[0].context.char_height})")
path = os.path.join(tempfile.mkdtemp(), "m.dxf"); doc.saveas(path)
import ezdxf; ok(len(ezdxf.readfile(path).modelspace().query("MULTILEADER")) == 1, "DXF kaydı")
# hizala
from cadapp import mleader as M
for e in list(msp): msp.delete_entity(e)
ed.index.built = False; ed.text.height = 2.5; ed.mleader_style = "Standard"
say("mld", "0,0", "10,10", "A"); say("mld", "5,-20", "22,-12", "B"); say("mld", "8,-40", "15,-31", "C")
mls = [e for e in msp if e.dxftype() == "MULTILEADER"]
tips_before = sorted((round(L.lines[0].vertices[0].x, 6), round(L.lines[0].vertices[0].y, 6)) for m in mls for L in m.context.leaders)
ref = mls[0]; a = M._anchor(ref)
olds, news = M.align(mls, ref, (0, -1))
for o, n in zip(olds, news): pass
xs = {round(M._anchor(n).x, 6) for n in news} | {round(a.x, 6)}
ok(len(xs) == 1, f"dikey hizalandı: x={xs}")
tips_after = sorted((round(L.lines[0].vertices[0].x, 6), round(L.lines[0].vertices[0].y, 6)) for m in news + [ref] for L in m.context.leaders)
ok(tips_after == tips_before, "ok uçları yerinde kaldı")
o2, n2 = M.align(mls, ref, (0, -1), spacing=7.0)
ys = sorted([M._anchor(n).y for n in n2] + ([M._anchor(ref).y] if ref not in o2 else []), reverse=True)
ok(len(ys) == 3 and all(abs((ys[i] - ys[i + 1]) - 7.0) < 1e-6 for i in range(2)), f"eşit aralık 7: {[round(y,2) for y in ys]}")
ed.set_selection(mls); say("mla", "0.5,0.5" if False else ""); 
ed.end_tool(); ed.set_selection(mls); ed.start_tool("mleaderalign"); ed.tool.on_point((M._anchor(ref).x, M._anchor(ref).y)); ed.tool.on_point((M._anchor(ref).x, M._anchor(ref).y - 50))
mls2 = [e for e in msp if e.dxftype() == "MULTILEADER"]
ok(len({round(M._anchor(m).x, 6) for m in mls2}) == 1, "MLA komutu hizaladı")
ed.undo(); ok(len({round(M._anchor(m).x, 6) for m in msp if m.dxftype() == "MULTILEADER"}) > 1, "geri al")
# topla
mls = [e for e in msp if e.dxftype() == "MULTILEADER"]
ed.set_selection(mls); ed.start_tool("mleadercollect"); ed.tool.on_point((60, 0))
mm = [e for e in msp if e.dxftype() == "MULTILEADER"]
ok(len(mm) == 1 and len(mm[0].context.leaders[0].lines) + len(mm[0].context.leaders) - 1 >= 3, f"tek leader, {sum(len(L.lines) for L in mm[0].context.leaders)} ok çizgisi")
ok(mm and all(x in mm[0].context.mtext.default_content for x in ("A", "B", "C")), f"yazılar birleşti: {mm and mm[0].context.mtext.default_content}")
ok(len(list(mm[0].virtual_entities())) >= 4, "çizilebiliyor")
ed.undo(); ok(len([e for e in msp if e.dxftype() == "MULTILEADER"]) == 3, "toplamayı geri al")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
