"""Katman araçları ve katman durumları."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import layertools as lt
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
ed.scale = 1.0
for n in ("A", "B", "C"): doc.layers.add(n)
la = msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"}); lb = msp.add_line((0, 5), (10, 5), dxfattribs={"layer": "B"}); lc = msp.add_line((0, 9), (10, 9), dxfattribs={"layer": "C"})
ed.index.built = False
on = lambda n: doc.layers.get(n).is_on()
# LAYISO
ed.set_selection([la]); say("layiso")
ok(on("A") and not on("B") and not on("C"), "LAYISO: yalnız A açık")
say("layuniso"); ok(on("B") and on("C"), "LAYUNISO geri açtı")
ed.undo(); ed.undo() if False else None
# LAYOFF / LAYFRZ / LAYLCK
ed.set_selection([lb]); say("layoff"); ok(not on("B"), "LAYOFF")
ed.undo(); ok(on("B"), "geri al")
ed.set_selection([lb]); say("layfrz"); ok(doc.layers.get("B").is_frozen(), "LAYFRZ")
say("laythw"); ok(not doc.layers.get("B").is_frozen(), "LAYTHW")
ed.set_selection([lc]); say("laylck"); ok(doc.layers.get("C").is_locked(), "LAYLCK")
say("layulk"); ok(not doc.layers.get("C").is_locked(), "LAYULK")
# LAYMCH
ed.index.built = False
ed.set_selection([la]); say("laymch"); say("5,5")
ok(ed.space.query("LINE")[0] is not None and sorted(e.dxf.layer for e in msp)[0] == "B" and [e.dxf.layer for e in msp].count("B") == 2, f"LAYMCH: A→B {[e.dxf.layer for e in msp]}")
# LAYMCUR / LAYCUR
ed.set_selection([lc]); say("laymcur"); ok(ed.layer == "C", "LAYMCUR geçerli katman C")
ed.set_selection([[e for e in msp if e.dxf.layer == "B"][0]]); say("laycur")
ok([e.dxf.layer for e in msp].count("C") == 2, "LAYCUR: nesne geçerli katmana (C) taşındı")
# LAYMRG
ed.index.built = False
b_ent = [e for e in msp if e.dxf.layer == "B"][0]; c_ent = [e for e in msp if e.dxf.layer == "C"][0]
ed.layer = "0"
ed.set_selection([b_ent]); say("laymrg"); say("5,9")
ok("B" not in doc.layers and all(e.dxf.layer == "C" for e in msp), "LAYMRG: B silindi, hepsi C")

# katman durumu
doc.layers.add("X"); doc.layers.get("X").off()
lt.save_state(doc, "Plan"); ok(lt.state_names(doc) == ["Plan"], "durum kaydedildi")
doc.layers.get("X").on(); doc.layers.get("C").freeze(); doc.layers.get("C").color = 3
snap = lt.load_state(doc, "Plan")
lt.change_layers(ed, lambda: lt.apply_snapshot(doc, snap), "geri yükle")
ok(not doc.layers.get("X").is_on() and not doc.layers.get("C").is_frozen(), "durum geri yüklendi (X kapalı, C çözük)")
ed.undo(); ok(doc.layers.get("X").is_on() and doc.layers.get("C").is_frozen(), "geri al: durum öncesine döndü")
# uzun durum (parçalama) ve kalıcılık
for i in range(120): doc.layers.add(f"UZUN_KATMAN_ADI_{i}")
lt.save_state(doc, "Uzun"); s2 = lt.load_state(doc, "Uzun"); ok(len(s2) > 120 and "UZUN_KATMAN_ADI_119" in s2, "uzun durum parçalanıp okundu")
path = os.path.join(tempfile.mkdtemp(), "t.dxf"); doc.saveas(path)
import ezdxf; d2 = ezdxf.readfile(path)
ok("Plan" in lt.state_names(d2) and lt.load_state(d2, "Plan") is not None, "durumlar dosyada kalıcı")
ok(lt.rename_state(d2, "Plan", "Yeni") and lt.state_names(d2) == ["Uzun", "Yeni"], "yeniden adlandır")
ok(lt.delete_state(d2, "Yeni") and lt.state_names(d2) == ["Uzun"], "sil")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
