"""DIMBREAK (otomatik/elle/kaldır, tutamaçla yeniden çizimde korunur, geri al) ve DIMJOGGED (LARGE_RADIAL_DIMENSION, kayıt, seçim, taşıma)."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import dimbreak as B
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
ed.scale = 1.0; ed.dim.scale, ed.dim.unit = 1, "mm"; ed.dim.resize(); ed.dim.tick = False; ed.assoc_on = False
def dimlines(d):
    if d.dxf.get("handle") is None:                        # çizime eklenmemiş kopya: geometri bloğuna bak
        return [v for v in d.doc.blocks.get(d.dxf.geometry) if v.dxftype() == "LINE"]
    return [v for v in d.virtual_entities() if v.dxftype() == "LINE"]
# yatay ölçü (0,0)-(100,0), ölçü çizgisi y=20; onu kesen dikey çizgi x=50, uzantı çizgisini kesen yatay çizgi y=10
say("dli", "0,0", "100,0", "50,20"); ed.end_tool()
d = [e for e in msp if e.dxftype() == "DIMENSION"][0]
n0 = len(dimlines(d))
v = msp.add_line((50, -5), (50, 40)); hz = msp.add_line((-10, 10), (110, 10)); far = msp.add_line((500, 500), (600, 500))
ed.index.built = False
ok(sorted(B.crossing_handles(ed, d)) == sorted([v.dxf.handle, hz.dxf.handle]), "otomatik: kesen iki nesne bulundu, uzaktaki yok")
ed.set_selection([d]); say("dimbreak", "")
d1 = [e for e in msp if e.dxftype() == "DIMENSION"][0]
n1 = len(dimlines(d1))
ok(n1 == n0 + 3, f"ölçü çizgisi 1, uzantılar 2 yerden bölündü: {n0} → {n1}")
ok(B.get_break(d1)["gap"] == 2.5, "boşluk = ok boyu")
gapok = not any(min(abs(l.dxf.start.x - 50), abs(l.dxf.end.x - 50)) < 1.2 and abs(l.dxf.start.y - 20) < 1e-6 and min(l.dxf.start.x, l.dxf.end.x) < 50 < max(l.dxf.start.x, l.dxf.end.x) for l in dimlines(d1))
ok(gapok, "x=50'de ölçü çizgisi boşlukta")
# tutamaçla ölçü çizgisini taşı → kopukluk korunur
from cadapp import grips
g = [g for g in grips.grips_of(d1) if g.kind == "dim_line"] if hasattr(grips, "grips_of") else []
if g:
    n2 = grips.apply_grip(g[0], (50, 30)) if hasattr(grips, "apply_grip") else None
else:
    n2 = None
from cadapp.grips import apply_dim_grip
class G: pass
gg = G(); gg.e = d1; gg.kind = "dim_text"; gg.idx = 0
n2 = apply_dim_grip(gg, (60, 20))
def crosses50(dd):
    return any(abs(l.dxf.start.y - 20) < 1e-6 and abs(l.dxf.end.y - 20) < 1e-6 and min(l.dxf.start.x, l.dxf.end.x) < 50 < max(l.dxf.start.x, l.dxf.end.x) for l in dimlines(dd))
gg0 = G(); gg0.e = [e for e in msp if e.dxftype() == "DIMENSION"][0]; gg0.kind = "dim_text"; gg0.idx = 0
ok(n2 is not None and not crosses50(n2) and B.get_break(n2), "tutamaçla yeniden çizimde kopukluk korundu (x=50 boşlukta)")
# kesen nesne taşınırsa, ölçü yeniden çizilince yeni yerde kesilir
v.dxf.start, v.dxf.end = (30, -5, 0), (30, 40, 0)
n3 = apply_dim_grip(gg, (60, 20))
ok(any(abs(max(l.dxf.start.x, l.dxf.end.x) - 28.75) < 1e-6 for l in dimlines(n3) if abs(l.dxf.start.y - 20) < 1e-6), "kesen taşındı: yeni yerde boşluk")
v.dxf.start, v.dxf.end = (50, -5, 0), (50, 40, 0)
ed.undo(); ok(len(dimlines([e for e in msp if e.dxftype() == "DIMENSION"][0])) == n0, "geri al: kopuksuz ölçü")
ed.redo()
d1 = [e for e in msp if e.dxftype() == "DIMENSION"][0]
ed.set_selection([d1]); say("dimbreak", "k")
d2 = [e for e in msp if e.dxftype() == "DIMENSION"][0]
ok(len(dimlines(d2)) == n0 and B.get_break(d2) is None, "K: kopukluk kaldırıldı")
# elle: yalnız dikey çizgi, boşluk 6
ed.set_selection([d2]); ed.start_tool("dimbreak"); ed.tool.on_text("6"); ed.tool.on_point((50, 35)); ed.tool.on_enter()
d3 = [e for e in msp if e.dxftype() == "DIMENSION"][0]
ok(len(dimlines(d3)) == n0 + 1 and B.get_break(d3)["gap"] == 6.0, f"elle seçilen tek nesne, boşluk 6 ({len(dimlines(d3))})")
xs = sorted(round(max(l.dxf.start.x, l.dxf.end.x), 6) for l in dimlines(d3) if abs(l.dxf.start.y - 20) < 1e-6 and abs(l.dxf.end.y - 20) < 1e-6)
ok(47.0 in xs, f"boşluk 6: parça 47'de bitiyor {xs}")
# DXF kaydı ve yeniden açma
p = os.path.join(tempfile.mkdtemp(), "b.dxf"); w.cad.save_dxf(p) if hasattr(w.cad, "save_dxf") else doc.saveas(p)
import ezdxf
d4 = ezdxf.readfile(p).modelspace().query("DIMENSION")[0]
ok(B.get_break(d4) is not None and len([v for v in d4.virtual_entities() if v.dxftype() == "LINE"]) == n0 + 1, "kayıt/açma sonrası kopuk blok duruyor")
# ---- DIMJOGGED ----
for e in list(msp): msp.delete_entity(e)
ed.index.built = False
arc = msp.add_arc((0, 0), 1000, 30, 80); ed.index.built = False
ed.start_tool("dimjogged")
mx, my = 1000 * math.cos(math.radians(55)), 1000 * math.sin(math.radians(55))
ed.tool.on_point((1000 * math.cos(math.radians(50)), 1000 * math.sin(math.radians(50))))
ed.tool.on_point((mx * 0.7 + 30, my * 0.7 - 30))      # yapay merkez
pv = ed.tool.preview((mx, my)); ok(len(pv) >= 2, "önizleme")
ed.tool.on_point((mx, my))                             # ölçü çizgisi yönü
ed.tool.on_point((mx * 0.85, my * 0.85))               # kırık
J = msp.query("LARGE_RADIAL_DIMENSION")
ok(len(J) == 1, "LARGE_RADIAL_DIMENSION eklendi")
j = J[0]
ok(math.dist((j.dxf.chord_point.x, j.dxf.chord_point.y), (mx, my)) < 1e-6, "ok ucu yay üstünde")
txt = [v for v in j.virtual_entities() if v.dxftype() == "TEXT"]
ok(txt and txt[0].dxf.text == "R1000", f"yazı R1000: {txt and txt[0].dxf.text}")
ok(len([v for v in j.virtual_entities() if v.dxftype() == "LINE"]) >= 3, "zikzaklı ölçü çizgisi")
ed.index.built = False
ok(ed.pick((mx * 0.95, my * 0.95), 2.0) is j, "çizgisine tıklayınca seçilir")
ed.set_selection([j]); say("m", "0,0", "100,0"); ed.end_tool()
j2 = msp.query("LARGE_RADIAL_DIMENSION")[0]
ok(abs(j2.dxf.chord_point.x - (mx + 100)) < 1e-6 and any(abs(v.dxf.insert.x - txt[0].dxf.insert.x - 100) < 1e-6 for v in j2.virtual_entities() if v.dxftype() == "TEXT"), "taşıma: nokta ve görünüş birlikte")
ed.set_selection([j2]); say("co", "0,0", "0,-300"); ed.end_tool()
ok(len(msp.query("LARGE_RADIAL_DIMENSION")) == 2 and all(list(x.virtual_entities()) for x in msp.query("LARGE_RADIAL_DIMENSION")), "kopyanın da görünüşü var")
p = os.path.join(tempfile.mkdtemp(), "j.dxf"); doc.saveas(p)
dj = ezdxf.readfile(p).modelspace().query("LARGE_RADIAL_DIMENSION")
ok(len(dj) == 2 and dj[0].dxf.actual_measurement == 1000 and [v.dxftype() for v in dj[0].virtual_entities()], "kayıt/açma")
ed.undo(); ed.undo(); ed.undo(); ok(not msp.query("LARGE_RADIAL_DIMENSION"), "geri al")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
