"""REFEDIT / REFCLOSE: yerinde düzenle, kaydet/vazgeç, döndürülmüş ve ölçekli blok, kilitli dış nesneler, geri al sınırı."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import refedit
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
near = lambda a, b, t=1e-6: abs(a - b) < t
ed.scale = 1.0
blk = doc.blocks.new("KAPI"); blk.add_line((0, 0), (10, 0)); blk.add_circle((5, 5), 1)
i1 = msp.add_blockref("KAPI", (100, 0), dxfattribs={"rotation": 90, "xscale": 2, "yscale": 2})
i2 = msp.add_blockref("KAPI", (0, 0))
other = msp.add_line((500, 500), (600, 500))
ed.create("line", a=(-50, -50), b=(-40, -50))   # geri al yığınında önceki bir işlem
n_undo = len(ed._undo)
ed.index.built = False
say("refedit", "100,10")
st = refedit.active(ed)
ok(st is not None and i1.dxf.invisible == 1, "düzenleme başladı, asıl blok gizli")
ws = refedit.working_set(ed)
L = [e for e in ws if e.dxftype() == "LINE"][0]
ok(near(L.dxf.start.x, 100) and near(L.dxf.end.y, 20) and near(L.dxf.end.x, 100, 1e-6), f"çizgi yerinde: döndü ve ölçeklendi ({L.dxf.end.x:.3f},{L.dxf.end.y:.3f})")
ok(ed.pick((550, 500), 1.0) is None, "dıştaki nesne seçilemez")
# düzenle: çizgiyi sil, yeni çizgi ekle
ed.erase([L]); ed.create("line", a=(90, 0), b=(90, 20))
say("u")                                    # yeni çizgiyi geri al: olur
ok(len(refedit.working_set(ed)) == 1, "düzenleme içinde geri al çalışır")
ed.create("line", a=(90, 0), b=(90, 20))
say("u"); say("u"); say("u"); say("u")     # sınıra kadar
ok(len(ed._undo) >= st["undo_len"], "başlangıçtan geriye geri al yok")
ed.create("line", a=(90, 0), b=(90, 20))
ok(len(refedit.working_set(ed)) >= 2, "çalışma kümesi")
before_ws = len(refedit.working_set(ed))
say("refclose", "k")
ok(refedit.active(ed) is None and not i1.dxf.hasattr("invisible"), "kapandı, blok görünür")
ok(len(list(blk)) == before_ws, f"blok içeriği güncellendi ({len(list(blk))} nesne)")
nl = [e for e in blk if e.dxftype() == "LINE"]
pts = sorted((round(e.dxf.start.x, 6), round(e.dxf.start.y, 6), round(e.dxf.end.x, 6), round(e.dxf.end.y, 6)) for e in nl)
ok(any(p == (0.0, 5.0, 10.0, 5.0) or p == (10.0, 5.0, 0.0, 5.0) for p in pts), f"yeni çizgi blok koordinatına çevrildi {pts}")
ok(not [e for e in msp if e.dxftype() == "LINE" and abs(e.dxf.start.x - 90) < 1e-9], "geçici nesneler çizimden kalktı")
ok(len(ed._undo) == n_undo, f"geri al yığını başlangıçtaki gibi ({len(ed._undo)} / {n_undo})")
# vazgeç
say("refedit", "0,0"); c0 = len(list(blk))
for e in refedit.working_set(ed): ed.erase([e])
say("refclose", "v")
ok(len(list(blk)) == c0, "vazgeç: blok değişmedi")
ok(len([e for e in msp if e.dxftype() == "INSERT"]) == 2, "iki yerleştirme duruyor")
# kayıt koruması
say("refedit", "0,0")

from PySide6.QtWidgets import QMessageBox
QMessageBox.information = staticmethod(lambda *a, **k: None)
ok(w._save_to(__import__("pathlib").Path(tempfile.mkdtemp()) / "x.dxf") is False, "düzenleme açıkken kayıt engellendi")
say("refclose", "v")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
