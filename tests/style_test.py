"""Çizgi tipi / kalınlık / renk özellikleri, yazı araçları, yazı stilleri."""
import os, sys, tempfile, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from cadapp.main_window import MainWindow
from cadapp import props
app = QApplication([]); w = MainWindow(); w.resize(1300, 800); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
def last(): return list(msp)[-1]

# --- yeni belge: temiz yazı stilleri
ok([s.dxf.name for s in doc.styles] == ["Standard"], f"yeni belgede yalnız Standard stili: {[s.dxf.name for s in doc.styles]}")
ok("DASHED" in doc.linetypes and "CENTER" in doc.linetypes, "standart çizgi tipleri yüklü")

# --- geçerli özellikler yeni nesnelere uygulanır
ed.cur_color, ed.cur_linetype, ed.cur_lineweight = ("aci", 1), "DASHED", 50
l = ed.create("line", a=(0, 0), b=(100, 0))
ok(l.dxf.color == 1 and l.dxf.linetype == "DASHED" and l.dxf.lineweight == 50, f"yeni çizgi: renk {l.dxf.color}, tip {l.dxf.linetype}, kalınlık {l.dxf.lineweight}")
ed.cur_color, ed.cur_linetype, ed.cur_lineweight = props.BYLAYER_COLOR, "BYLAYER", -1
l2 = ed.create("line", a=(0, 10), b=(100, 10))
ok(l2.dxf.get("color", 256) == 256 and l2.dxf.get("linetype", "BYLAYER").upper() == "BYLAYER", "KATMANDAN: nitelik yazılmaz")
# kütüphaneden eksik tip otomatik yüklenir
assert "HIDDEN" not in doc.linetypes
ed.cur_linetype = "HIDDEN"; l3 = ed.create("line", a=(0, 20), b=(100, 20)); ed.cur_linetype = "BYLAYER"
ok("HIDDEN" in doc.linetypes and l3.dxf.linetype == "HIDDEN", "eksik çizgi tipi kütüphaneden eklendi")

# --- seçime uygulama + geri al
ed.set_selection([l2]); ed.set_props([l2], color=("rgb", 0x336699), lineweight=100, linetype="CENTER")
n = [e for e in msp if e.dxftype() == "LINE" and abs(e.dxf.start.y - 10) < 1e-9][0]
ok(n.dxf.true_color == 0x336699 and n.dxf.lineweight == 100 and n.dxf.linetype == "CENTER", "seçime renk/kalınlık/tip uygulandı")
ed.undo(); n = [e for e in msp if e.dxftype() == "LINE" and abs(e.dxf.start.y - 10) < 1e-9][0]
ok(not n.dxf.hasattr("true_color") and n.dxf.get("lineweight", -1) == -1, "geri al")
ed.redo()
# araç çubuğu açılırları seçime göre güncellenir
n = [e for e in msp if e.dxftype() == "LINE" and abs(e.dxf.start.y - 10) < 1e-9][0]
ed.set_selection([n]); app.processEvents()
ok(w.props.ltype.currentText() == "CENTER" and w.props.weight.currentText() == "1.00 mm" and w.props.color.currentText().startswith("RGB"),
   f"çubuk seçimi gösterir: {w.props.color.currentText()} / {w.props.ltype.currentText()} / {w.props.weight.currentText()}")
ed.set_selection([n, l]); ok(w.props.ltype.currentIndex() == -1, "karışık seçimde boş gösterilir")
ed.clear_selection()
# çubuktan seçim yoksa → geçerli ayar
w.props.weight.setCurrentIndex(w.props.weight.findData(25)); w.props._weight_picked(0)
ok(ed.cur_lineweight == 25, "seçim yokken çubuk geçerli ayarı değiştirir"); ed.cur_lineweight = -1; w.props.sync()

# --- katman paneli: yeni katman, renk/tip/kalınlık, geçerli, sil
doc.layers.add("DUVAR"); w.layers.load(doc, "0"); w._layers_edited()
ok(w.layer_box.findText("DUVAR") >= 0, "yeni katman açılırda")
lay = doc.layers.get("DUVAR"); lay.dxf.linetype = "DASHED"; lay.dxf.lineweight = 35; lay.rgb = (200, 50, 50); w._layers_edited()
items = [w.layers.topLevelItem(i) for i in range(w.layers.topLevelItemCount())]
row = [it for it in items if it.text(0) == "DUVAR"][0]
ok(row.text(2) == "DASHED" and row.text(3) == "0.35 mm" and row.text(1).startswith("RGB"), f"panel satırı: {[row.text(i) for i in range(4)]}")
w._set_current_layer("DUVAR"); ok(ed.layer == "DUVAR", "geçerli katman")
l4 = ed.create("line", a=(0, 40), b=(10, 40)); ok(l4.dxf.layer == "DUVAR", "yeni nesne geçerli katmanda")
ok(w._layer_used("DUVAR") and not w._layer_used("YOK"), "katman kullanımda mı")

# --- çizgi tipi LTSCALE ve kalınlık görüntüsü
before = w.view.scene().items()
doc.header["$LTSCALE"] = 10.0; w.view.render_doc(doc)
from PySide6.QtWidgets import QGraphicsLineItem, QGraphicsPathItem
widths_on = sorted({round(it.pen().widthF(), 2) for it in w.view.scene().items() if hasattr(it, "pen")})
w.view.set_lw_display(False)
widths_off = sorted({round(it.pen().widthF(), 2) for it in w.view.scene().items() if hasattr(it, "pen")})
w.view.set_lw_display(True)
ok(len(widths_on) > len(widths_off) or max(widths_on) > max(widths_off), f"kalınlık gösterimi: açık {widths_on} / kapalı {widths_off}")

# --- yazı: tek satır
ed.layer = "0"
say("dt", "10,10")                 # nokta → yükseklik istenir
ok(ed.tool.stage == 1, "yazı: yükseklik soruldu")
say("50")                          # yükseklik
ok(ed.tool.stage == 2, "yazı: açı soruldu")
say("")                            # açı = 0
ok(ed.tool.stage == 3 and ed.tool.text_input, "yazı: metin bekleniyor")
say("Merhaba Çiğdem İş 1234")
t = [e for e in msp if e.dxftype() == "TEXT"][-1]
ok(t.dxf.text == "Merhaba Çiğdem İş 1234" and abs(t.dxf.height - 50) < 1e-9 and t.dxf.style == "Standard", f"TEXT oluştu: {t.dxf.text!r} h={t.dxf.height}")
ok(abs(t.dxf.insert.x - 10) < 1e-9, "yerleşim noktası")
say("ikinci satır")
ts = [e for e in msp if e.dxftype() == "TEXT"]
ok(len(ts) == 2 and abs(ts[1].dxf.insert.y - (10 - 1.6 * 50)) < 1e-6, f"ikinci satır aşağıda: y={ts[1].dxf.insert.y}")
say("")
ok(ed.tool is None, "boş Enter bitirir")
ed.undo(); ed.undo(); ok(len([e for e in msp if e.dxftype() == "TEXT"]) == 0, "geri al")
# aynı yükseklik hatırlanır, açı ve hizalama
say("dt", "orta"); ok(ed.text.justify == "center", "hizalama seçimi")
say("0,0", "", "90", "Dikey")
t = [e for e in msp if e.dxftype() == "TEXT"][-1]
ok(abs(t.dxf.rotation - 90) < 1e-9 and abs(t.dxf.height - 50) < 1e-9 and t.dxf.halign == 1, f"açı 90, hizalama orta (halign={t.dxf.halign}), yükseklik hatırlandı")
say(""); ed.text.justify = "left"

# --- çok satırlı yazı
ged = []; ed.dialogRequested.disconnect(); ed.dialogRequested.connect(ged.append)
say("mt", "0,200", "400,100")
ok(ed.pending == (0.0, 200.0, 400.0) and ged == ["mtext"], f"kutu: {ed.pending}")
from cadapp.textdialog import TextDialog
d = TextDialog(w, ed, box=ed.pending); d.edit.setPlainText("Birinci satır\nİkinci satır"); d.height.setValue(40); d.accept()
m = [e for e in msp if e.dxftype() == "MTEXT"][-1]
ok(m.text == "Birinci satır\\Pİkinci satır" and m.dxf.width == 400 and m.dxf.char_height == 40, f"MTEXT: {m.text!r} w={m.dxf.width}")
# --- düzenleme
d = TextDialog(w, ed, entity=m); ok(d.edit.toPlainText() == "Birinci satır\nİkinci satır", "düzenleme penceresi içeriği gösterir")
d.edit.setPlainText("Yeni metin"); d.accept()
m2 = [e for e in msp if e.dxftype() == "MTEXT"][-1]; ok(m2.text == "Yeni metin", "MTEXT düzenlendi")
t = [e for e in msp if e.dxftype() == "TEXT"][-1]
d = TextDialog(w, ed, entity=t); d.edit.setText("Düzenlendi"); d.accept()
ok([e for e in msp if e.dxftype() == "TEXT"][-1].dxf.text == "Düzenlendi", "TEXT düzenlendi")
ed.undo(); ok([e for e in msp if e.dxftype() == "TEXT"][-1].dxf.text == "Dikey", "düzenleme geri alınır")
# komutla düzenleme aracı
got = []; ed.dialogRequested.disconnect(); ed.dialogRequested.connect(got.append)
tt = [e for e in msp if e.dxftype() == "TEXT"][-1]
say("ed"); say(f"{tt.dxf.insert.x},{tt.dxf.insert.y}")
ok(got == ["textedit_dialog"] and ed.pending is not None, f"DDEDIT aracı yazıyı buldu: {got}")
ed.pending = None

# --- yazı stilleri
from cadapp.textdialog import StyleDialog, font_file_for
f = font_file_for("DejaVu Sans"); ok(f.lower().endswith((".ttf", ".otf")), f"yazıtipi dosyası bulundu: {f}")
sd = StyleDialog(w, ed)
doc.styles.new("Teknik", dxfattribs={"font": f}); sd._fill("Teknik")
ok(sd._name() == "Teknik", "yeni stil listede seçili")
sd.width.setValue(0.8); sd.oblique.setValue(15); sd._store(); sd.accept()
s = doc.styles.get("Teknik"); ok(abs(s.dxf.width - 0.8) < 1e-9 and abs(s.dxf.oblique - 15) < 1e-9, f"stil kaydedildi: width={s.dxf.width} oblique={s.dxf.oblique}")
ed.text.style = "Teknik"; say("dt", "0,-500", "30", "", "Teknik stil")
t = [e for e in msp if e.dxftype() == "TEXT"][-1]; ok(t.dxf.style == "Teknik", "yeni yazı geçerli stille"); say("")
# --- görüntü: yazı ve çizgi tipleri sahnede
w.view.render_doc(doc); w.view.fit(); app.processEvents()
ok(len(w.view.scene().items()) > 3, "sahne çizildi")
# --- kaydet / oku
import ezdxf
out = os.path.join(tempfile.mkdtemp(), "s.dxf"); w.cad.save_dxf(out); r = ezdxf.readfile(out)
ok("Teknik" in r.styles and "DASHED" in r.linetypes and r.header.get("$LTSCALE") == 10.0, "DXF'te stil, çizgi tipi ve LTSCALE korundu")
w.grab().save(sys.argv[1] + "/style.png") if len(sys.argv) > 1 else None
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
