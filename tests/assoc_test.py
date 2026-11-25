"""Ölçülerin nesnelere bağlanması."""
import os, sys, tempfile, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import assoc
from cadapp.grips import grips_for, apply_grip
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
w._ask_open_again = lambda name: True      # aynı dosya zaten açık: yine de yeni sekmede aç
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def dims(): return [e for e in msp if e.dxftype() == "DIMENSION"]
def lines(): return [e for e in msp if e.dxftype() == "LINE"]
def line_at(x, y):
    for l in lines():
        if abs(l.dxf.start.x - x) < 1e-6 and abs(l.dxf.start.y - y) < 1e-6: return l
def meas(d): return round(d.get_measurement(), 3)
ed.osnap = False

# --- lineer ölçü + bağ kurma
ed.create("line", a=(0, 0), b=(3000, 0)); ed.create("line", a=(3000, 1000), b=(3000, 2000))
l1 = lines()[0]; l2 = lines()[1]
say("dli", "0,0", "3000,0", "1500,-500", "")
d = dims()[0]; refs = assoc.refs_of(d)
ok(set(refs) == {"p2", "p3"}, f"ölçü iki uca bağlandı: {sorted(refs)}")
ok(assoc.uid_of(line_at(0, 0)) , "kaynak çizgiye kimlik verildi")
n_ops = len(ed._undo)
ed.undo(); ok(not dims() and not assoc.uid_of(line_at(0, 0)), "geri al: ölçü gitti, kimlik de geri alındı (tek işlem)")
ed.redo(); d = dims()[0]; ok(set(assoc.refs_of(d)) == {"p2", "p3"} and assoc.uid_of(line_at(0, 0)), "yinele: bağlar korundu")

# --- uç tutamağı ile kaynağı değiştir → ölçü güncellenir
l = line_at(0, 0); g = [x for x in grips_for(l) if x.kind == "end" and x.idx == 1][0]   # (3000,0) ucu
ed.set_selection([l]); ed.replace([l], [apply_grip(g, (4000, 0))])
d = dims()[0]; ok(meas(d) == 4000, f"çizgi uzayınca ölçü 4000 oldu: {meas(d)}")
ok(abs(d.dxf.defpoint.y + 500) < 1e-6, f"ölçü çizgisi aynı uzaklıkta: y={d.dxf.defpoint.y}")
ed.undo(); ok(meas(dims()[0]) == 3000 and abs(line_at(0, 0).dxf.end.x - 3000) < 1e-6, "geri al: çizgi VE ölçü birlikte eski haline döndü")
ed.redo(); ok(meas(dims()[0]) == 4000, "yinele")
# --- taşı: kaynağın başlangıç ucu kaymaz ama tüm çizgi taşınır
l = line_at(0, 0); ed.set_selection([l]); say("m", "0,0", "0,300")
d = dims()[0]; ok(abs(d.dxf.defpoint2.y - 300) < 1e-6 and meas(d) == 4000, f"çizgi taşınınca ölçünün ilk noktası da taştı: {d.dxf.defpoint2}")
ed.undo()
# --- kopya bağlı değildir
l = line_at(0, 0); ed.set_selection([l]); say("co", "0,0", "0,1000", "")
cp = [x for x in lines() if abs(x.dxf.start.y - 1000) < 1e-6][0]
ok(assoc.uid_of(cp) is None, "kopyada kimlik yok")
ed.set_selection([cp]); say("m", "0,0", "500,0"); ok(meas(dims()[0]) == 4000, "kopyayı taşımak ölçüyü etkilemez")
ed.undo(); ed.undo()
# --- ölçüyü tek başına taşımak bağı koparır
d = dims()[0]; ed.set_selection([d]); say("m", "0,0", "0,-200")
ok(not assoc.refs_of(dims()[0]), f"ölçü tek başına taşınınca bağ koptu: {assoc.refs_of(dims()[0])}")
l = line_at(0, 0); ed.set_selection([l]); say("m", "0,0", "0,50"); ok(meas(dims()[0]) == 4000 and abs(dims()[0].dxf.defpoint2.y + 200) < 1e-6, "kopmuş ölçü kaynağı izlemez")
ed.undo(); ed.undo()
# --- ölçü + kaynak birlikte taşınır
ed.set_selection(list(msp)); say("m", "0,0", "100,100")
d = dims()[0]; ok(meas(d) == 4000 or meas(d) == 3000, f"hepsi birlikte taşındı: {meas(d)}")
ok(set(assoc.refs_of(d)) == {"p2", "p3"}, "bağlar korundu")
ed.undo()
# --- uzantı noktası tutamağı sürükleyince bağ kopar (yalnız o nokta)
d = dims()[0]; gd = [x for x in grips_for(d) if x.kind == "dim_ext" and x.idx == 0][0]
ed.replace([d], [apply_grip(gd, (-200, 0))]); d = dims()[0]
ok(set(assoc.refs_of(d)) == {"p3"}, f"sürüklenen nokta koptu, öbürü kaldı: {sorted(assoc.refs_of(d))}")
ed.undo()
# --- silme: ölçü kalır
ed.set_selection([line_at(0, 0)]); ed.erase(list(ed.selection)); ok(len(dims()) == 1, "kaynak silinince ölçü kalır"); ed.undo()

# --- yarıçap ölçüsü
for e in list(msp): pass
c = ed.create("circle", c=(8000, 0), r=500); say("dra", "8500,0", "9000,300")
rd = dims()[-1]; ok(set(assoc.refs_of(rd)) == {"c"}, f"yarıçap ölçüsü daireye bağlandı: {sorted(assoc.refs_of(rd))}")
c = [e for e in msp if e.dxftype() == "CIRCLE"][0]; ed.set_selection([c]); say("sc", "8000,0", "2")
rd = dims()[-1]; ok(abs(meas(rd) - 1000) < 1e-6, f"daire ölçeklenince yarıçap ölçüsü 1000: {meas(rd)}")
ed.undo(); ok(abs(meas(dims()[-1]) - 500) < 1e-6, "geri al")
c = [e for e in msp if e.dxftype() == "CIRCLE"][0]; ed.set_selection([c]); say("m", "0,0", "1000,0")
rd = dims()[-1]; ok(abs(rd.dxf.defpoint.x - 9000) < 1e-6, f"daire taşınınca ölçü de taşındı: merkez {rd.dxf.defpoint}")
ed.undo()
# çap
say("ddi", "8500,0", "9000,300"); dd = dims()[-1]
c = [e for e in msp if e.dxftype() == "CIRCLE"][0]; ed.set_selection([c]); say("sc", "8000,0", "3")
ok(abs(meas(dims()[-1]) - 3000) < 1e-6, f"çap ölçüsü 3000: {meas(dims()[-1])}")
ed.undo(); ed.undo()

# --- açı ölçüsü
ed.create("line", a=(0, 5000), b=(1000, 5000)); ed.create("line", a=(0, 5000), b=(0, 6000))
say("dan", "0,5000", "1000,5000", "0,6000", "700,5700")
ad = dims()[-1]; ok(set(assoc.refs_of(ad)) == {"a1", "a2", "ac"}, f"açı ölçüsü üç noktaya bağlandı: {sorted(assoc.refs_of(ad))}")
ok(abs(meas(ad) - 90) < 1e-6, f"açı 90: {meas(ad)}")
arm = [l for l in lines() if abs(l.dxf.start.y - 5000) < 1e-6 and abs(l.dxf.end.y - 6000) < 1e-6][0]
ge = [x for x in grips_for(arm) if x.kind == "end" and x.idx == 1][0]
ed.replace([arm], [apply_grip(ge, (1000, 6000))]); ok(abs(meas(dims()[-1]) - 45) < 1e-6, f"kol uzayınca açı 45: {meas(dims()[-1])}")
ed.undo()

# --- bağ kapalıyken
ed.assoc_on = False; ed.create("line", a=(0, 8000), b=(500, 8000)); say("dli", "0,8000", "500,8000", "250,8200", ""); ok(not assoc.refs_of(dims()[-1]), "bağlama kapalıyken bağ kurulmaz"); ed.assoc_on = True

# --- DXF kaydet / yeniden aç: bağ sürer
from cadapp.document import CadDocument
from cadapp.editor import Editor
out = os.path.join(tempfile.mkdtemp(), "a.dxf"); w.cad.save_dxf(out)
w.open_path(out); ed2 = w.editor; msp2 = w.cad.msp
d2 = [e for e in msp2 if e.dxftype() == "DIMENSION" and set(assoc.refs_of(e)) == {"p2", "p3"} and abs(e.get_measurement() - 4000) < 1e-6]
ok(bool(d2), "kaydedilen dosyada bağlı ölçü var")
src = [l for l in msp2 if l.dxftype() == "LINE" and assoc.uid_of(l) and abs(l.dxf.start.x) < 1e-6 and abs(l.dxf.start.y) < 1e-6][0]
g2 = [x for x in grips_for(src) if x.kind == "end" and x.idx == 1][0]
ed2.replace([src], [apply_grip(g2, (5000, 0))])
ok(any(abs(e.get_measurement() - 5000) < 1e-6 for e in msp2 if e.dxftype() == "DIMENSION"), "yeniden açılan dosyada bağ çalışıyor")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
