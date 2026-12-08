"""Ölçü ayarları: uç tipi, yazı konumu/yönü/uzaklığı, uzantı çizgisi uzaklıkları, renk, ayırıcı, sonek;
ölçüye yazılır, DXF'te (ve ODA varsa DWG'de) korunur; pencere ölçek değişince oranları korur; biçim seçimleri hatırlanır."""
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.dimdialog import DimDialog, arrow_icon
from cadapp.dimension import ARROWS, DimSettings
import ezdxf

app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, msp = w.editor, w.cad.msp
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def dims(): return [e for e in msp if e.dxftype() == "DIMENSION"]
ed.assoc_on = False

# pencere: değerleri gir, kabul et
d = DimDialog(ed, w)
d.scale.setValue(50)
d.arrow.setCurrentIndex(d.arrow.findData("DOT"))
d.text_pos.setCurrentIndex(d.text_pos.findData("below"))
d.text_align.setCurrentIndex(d.text_align.findData("horizontal"))
d.text_gap.setValue(60); d.ext_offset.setValue(80); d.ext_beyond.setValue(150); d.arrow_size.setValue(90)
d.fixed_ext.setChecked(True); d.fixed_ext_len.setValue(400)
d.clr_dim.setCurrentIndex(d.clr_dim.findData(1)); d.clr_text.setCurrentIndex(d.clr_text.findData(3))
d.dsep.setCurrentIndex(d.dsep.findData(".")); d.suffix.setText(" cm"); d.dec.setValue(1)
d._preview()
ok(len(d.pv_scene.items()) > 10, f"önizleme çizildi ({len(d.pv_scene.items())} öğe)")
# ölçek değişince oranlar korunur
gap50 = d.text_gap.value()
d.scale.setValue(100)
ok(abs(d.text_gap.value() - gap50 * 2) < 1e-6 and abs(d.ext_offset.value() - 160) < 1e-6, "ölçek 1:50 → 1:100: uzunluklar iki katına çıktı")
d.scale.setValue(50)
d.accept()
s = ed.dim
ok((s.arrow, s.text_pos, s.text_align, s.dsep, s.suffix) == ("DOT", "below", "horizontal", ".", " cm"), "ayarlar editöre geçti")

say("dli", "0,0", "3000,0", "1500,500", "")
e = dims()[-1]
ov = e.dim_style_attributes() if hasattr(e, "dim_style_attributes") else None
from ezdxf.entities import DimStyleOverride
o = DimStyleOverride(e)
get = lambda k: o.get(k)
ok(get("dimblk") in ("DOT", "_DOT"), f"uç tipi ölçüde: {get('dimblk')!r}")
ok(get("dimtad") == 4 and get("dimtih") == 1 and get("dimtoh") == 1, "yazı altta ve yatay")
ok(abs(get("dimgap") - 60) < 1e-9 and abs(get("dimexo") - 80) < 1e-9 and abs(get("dimexe") - 150) < 1e-9, "yazı/uzantı uzaklıkları")
ok(get("dimfxlon") == 1 and abs(get("dimfxl") - 400) < 1e-9, "sabit uzantı uzunluğu")
ok(get("dimclrd") == 1 and get("dimclrt") == 3, "renkler")
ok(get("dimdsep") == 46 and get("dimpost") == "<> cm" and get("dimdec") == 1, "ayırıcı, sonek, ondalık")

# DXF gidiş-dönüş
tmp = tempfile.mkdtemp()
p = os.path.join(tmp, "olcu.dxf")
w.cad.doc.saveas(p)
d2 = ezdxf.readfile(p)
e2 = [x for x in d2.modelspace() if x.dxftype() == "DIMENSION"][-1]
o2 = DimStyleOverride(e2)
ok(o2.get("dimtad") == 4 and abs(o2.get("dimexo") - 80) < 1e-9 and o2.get("dimpost") == "<> cm", "DXF'e yazılıp okununca ayarlar duruyor")

# ODA varsa DWG gidiş-dönüş
try:
    from cadapp import oda
    conv = oda.find_converter()
except Exception:
    conv = None
if conv:
    from cadapp.document import CadDocument
    w.cad.path = None
    dwg = os.path.join(tmp, "olcu.dwg")
    try:
        doc3 = CadDocument.open(p)
        t, dwg_tmp, problems = doc3.prepare_dwg()
        doc3.commit_dwg(dwg_tmp, dwg)
        back = CadDocument.open(dwg)
        e3 = [x for x in back.doc.modelspace() if x.dxftype() == "DIMENSION"][-1]
        o3 = DimStyleOverride(e3)
        ok(o3.get("dimtad") == 4 and abs(o3.get("dimexo") - 80) < 1e-6 and (o3.get("dimblk") or "").upper().lstrip("_") == "DOT",
           f"DWG gidiş-dönüş: dimtad={o3.get('dimtad')} dimexo={o3.get('dimexo')} dimblk={o3.get('dimblk')!r}")
    except Exception as ex:
        ok(False, f"DWG gidiş-dönüş: {ex}")
else:
    print("ATLANDI DWG gidiş-dönüş (ODA yok)")

# biçim seçimleri yeni oturumda hatırlanır, uzunluklar ölçekten gelir
s2 = DimSettings(w.cad.doc)
ok((s2.arrow, s2.text_pos, s2.dsep, s2.suffix) == ("DOT", "below", ".", " cm") and abs(s2.text_gap - 0.75 * 50) < 1e-9,
   "yeni ayarlar: biçim hatırlandı, uzunluklar varsayılan")
# eski arayüz: tick
s2.tick = False; ok(s2.arrow == "", "tick=False → dolu ok"); s2.tick = True; ok(s2.arrow == "ARCHTICK", "tick=True → eğik çizgi")
ok(all(not arrow_icon(n).isNull() for n, _ in ARROWS), "tüm uç görselleri üretildi")

# ---- mevcut ölçüleri değiştirme ----
from cadapp.dimension import DIM_TYPES
for e in list(msp):
    if e.dxftype() in DIM_TYPES: msp.delete_entity(e)
ed.index.built = False
ed.dim.tick = True; ed.dim.text_pos = "above"
say("dli", "0,0", "2000,0", "1000,400", "")
say("dli", "0,1000", "2000,1000", "1000,1400", "")
say("dli", "0,2000", "2000,2000", "1000,2400", "")
a, b, c = dims()[-3:]
# üçüncünün yazısını elle taşı
from ezdxf.entities import DimStyleOverride as DSO
ed.set_selection([c]) if hasattr(ed, "set_selection") else None
nd = c.copy(); o = DSO(nd); o.user_location_override((1500, 2700)); o.render(); nd.virtual_block_content = None
ed.replace([c], [nd], select_new=False); c = nd
tm_before = tuple(round(v, 3) for v in c.dxf.text_midpoint)[:2]
blk = lambda e: (DSO(e).get("dimblk") or "").upper().lstrip("_")
ok(blk(a) == "ARCHTICK" and blk(b) == "ARCHTICK", "başlangıçta eğik çizgi")

ed.set_selection([a])
dd = DimDialog(ed, w)
ok(dd.scope.currentData() == "selected" and "(1)" in dd.scope.currentText(), f"seçim varken varsayılan: {dd.scope.currentText()}")
dd.arrow.setCurrentIndex(dd.arrow.findData("")); dd.text_pos.setCurrentIndex(dd.text_pos.findData("center"))
dd.accept()
now = dims()[-3:]
na = [d for d in now if abs(d.dxf.defpoint.y - 400) < 1e-6][0]
nb = [d for d in now if abs(d.dxf.defpoint.y - 1400) < 1e-6][0]
ok(dd.applied == 1 and blk(na) == "" and DSO(na).get("dimtad") == 0, "seçili ölçü: dolu ok, yazı içinde")
ok(blk(nb) == "ARCHTICK", "seçili olmayan ölçü değişmedi")
ok(abs(na.get_measurement() - 2000) < 1e-9, "ölçülen değer korundu")
ed.undo()
ua = [d for d in dims() if abs(d.dxf.defpoint.y - 400) < 1e-6][0]
ok(blk(ua) == "ARCHTICK", "geri al: eski haline döndü")

ed.set_selection([])
dd = DimDialog(ed, w)
dd.scope.setCurrentIndex(dd.scope.findData("all"))
dd.arrow.setCurrentIndex(dd.arrow.findData("DOT")); dd.accept()
ok(dd.applied == 3 and all(blk(d) == "DOT" for d in dims()), "tüm ölçüler: nokta uç")
nc = [d for d in dims() if abs(d.dxf.defpoint.y - 2400) < 1e-6][0]
ok(tuple(round(v, 3) for v in nc.dxf.text_midpoint)[:2] == tm_before, f"elle taşınmış yazı yerinde: {tm_before}")

# dosyanın kendi stili: geçersiz kılmalar temizlenir
w.cad.doc.dimstyles.new("PROJE", dxfattribs={"dimblk": "OPEN", "dimtxt": 50, "dimasz": 40})
dd = DimDialog(ed, w)
dd.style.setCurrentText("PROJE"); dd.scope.setCurrentIndex(dd.scope.findData("all")); dd.accept()
ok(all(d.dxf.dimstyle == "PROJE" and not DSO(d).dimstyle_attribs and blk(d) == "OPEN" for d in dims()), "dosya stiline geçti, geçersiz kılmalar kalktı, uç stilden (OPEN)")
ed.dim.style = None

# ---- stil kaydetme, varsayılan ----
from cadapp.dimension import default_style, DimSettings as DS2
doc = w.cad.doc
for e in list(msp):
    if e.dxftype() in DIM_TYPES: msp.delete_entity(e)
ed.index.built = False
ed.dim.style = None
dd = DimDialog(ed, w)
dd.arrow.setCurrentIndex(dd.arrow.findData("DOTBLANK")); dd.text_pos.setCurrentIndex(dd.text_pos.findData("below"))
dd.text_gap.setValue(33); dd.suffix.setText(" m")
ok(dd.create_style("MIMARI"), "yeni stil oluşturuldu")
st = doc.dimstyles.get("MIMARI")
ok(st.dxf.dimblk.upper().lstrip("_") == "DOTBLANK" and st.dxf.dimtad == 4 and abs(st.dxf.dimgap - 33) < 1e-9 and st.dxf.dimpost == "<> m",
   f"stil tablosunda değerler: {st.dxf.dimblk} {st.dxf.dimtad} {st.dxf.dimgap} {st.dxf.dimpost}")
ok(dd.style.currentData() == "MIMARI" and dd.save_btn.isEnabled(), "yeni stil seçili, Stile kaydet açık")
# Ayarlarım'a dönünce önceki değerler geri gelir, stile dönünce stilin değerleri
dd.style.setCurrentIndex(dd.style.findData(None)); dd.text_gap.setValue(10)
dd.style.setCurrentIndex(dd.style.findData("MIMARI"))
ok(abs(dd.text_gap.value() - 33) < 1e-6 and dd.arrow.currentData() == "DOTBLANK", "stil seçilince değerleri pencereye geldi")
dd.accept()
say("dli", "0,0", "2000,0", "1000,400", "")
m = dims()[-1]
ok(m.dxf.dimstyle == "MIMARI" and not DSO(m).dimstyle_attribs, "değiştirilmemiş stille çizilen ölçüde geçersiz kılma yok")
# stili değiştir → o stildeki ölçü güncellenir; geri al stili ve ölçüyü eski haline getirir
dd = DimDialog(ed, w)
ok(dd.style.currentData() == "MIMARI", "pencere stili hatırlıyor")
dd.arrow.setCurrentIndex(dd.arrow.findData("BOXFILLED")); n = dd.save_to_style("MIMARI"); dd.reject()
m2 = dims()[-1]
ok(n == 1 and doc.dimstyles.get("MIMARI").dxf.dimblk.upper().lstrip("_") == "BOXFILLED", "stile kaydet: stil ve 1 ölçü güncellendi")
ed.undo()
ok(doc.dimstyles.get("MIMARI").dxf.dimblk.upper().lstrip("_") == "DOTBLANK", "geri al: stil eski değerine döndü")
ed.redo()
ok(doc.dimstyles.get("MIMARI").dxf.dimblk.upper().lstrip("_") == "BOXFILLED", "yinele: stil yeni değerde")
# değiştirilmiş değerle (stile kaydetmeden) çizilen ölçüye geçersiz kılma yazılır
ed.dim.text_gap = 99
say("dli", "0,1000", "2000,1000", "1000,1400", "")
ok(abs(DSO(dims()[-1]).get("dimgap") - 99) < 1e-9, "stilden farklı değer ölçüye geçersiz kılma olarak yazıldı")
# varsayılan yap → dosyada kalır, yeniden açınca o stille başlar
dd = DimDialog(ed, w); dd.style.setCurrentIndex(dd.style.findData("MIMARI")); dd._default_clicked()
ok(default_style(doc) == "MIMARI" and "varsayılan" in dd.style.currentText(), "varsayılan yapıldı")
dd.reject()
p2 = os.path.join(tmp, "stil.dxf"); doc.saveas(p2)
r = DS2(ezdxf.readfile(p2))
ok(r.style == "MIMARI" and r.arrow == "BOXFILLED" and r.text_pos == "below" and r.suffix == " m", f"DXF açılınca varsayılan stil: {r.style} {r.arrow} {r.text_pos} {r.suffix!r}")
if conv:
    from cadapp.document import CadDocument
    d4 = CadDocument.open(p2); t, dwg_tmp, _ = d4.prepare_dwg(); dwg2 = os.path.join(tmp, "stil.dwg"); d4.commit_dwg(dwg_tmp, dwg2)
    r = DS2(CadDocument.open(dwg2).doc)
    ok(r.style == "MIMARI" and r.arrow == "BOXFILLED" and r.suffix == " m" and r.text_pos == "below", f"DWG açılınca varsayılan stil: {r.style} {r.arrow} {r.suffix!r}")
# yeni çizim: biçim ve kâğıt boyutları hatırlandı
r = DS2(ezdxf.new())
ok(r.style is None and r.arrow == "BOXFILLED" and abs(r.text_gap / r.factor() - 99 / 50) < 1e-6, f"yeni çizimde değerler: {r.arrow} {r.text_gap}")
ed.dim.style = None

# tarama penceresi: görseller, arama, seçim
from cadapp.drawmore import HatchDialog, hatch_patterns
hd = HatchDialog(w, ed)
ok(hd.grid.count() == len(hatch_patterns()) and all(not hd.grid.item(i).icon().isNull() for i in range(hd.grid.count())), f"{hd.grid.count()} desen görselli")
hd.search.setText("brick")
vis = [hd.grid.item(i).text() for i in range(hd.grid.count()) if not hd.grid.item(i).isHidden()]
ok(vis and all("BRICK" in v for v in vis), f"arama: {len(vis)} desen")
hd.select("EARTH"); hd.scale.setValue(7); hd.accept()
ok(ed.hatch["name"] == "EARTH" and ed.hatch["scale"] == 7, "tarama seçimi editöre geçti")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
