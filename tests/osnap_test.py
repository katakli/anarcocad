"""Nesne yakalama: her tür × nesne türü, tam (yaklaşık değil) koordinat. Bloğun içine yakalama, yay segmentli polyline,
elips, spline, ölçü tanım noktası, dik/teğet, kesişim (yay-doğru tam), yakın (yay üstünde tam)."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(900, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
AP = 0.6
def snap(kind, cur, last=None):
    """kind türüyle cur noktasında yakalama; last: önceki nokta (dik/teğet için)."""
    ed.index.built = False
    ed.start_tool("line")
    if last:
        ed.tool.on_point(last)
    ed.snap_override = {kind}
    h = ed._snap_point(cur, AP, {kind})
    ed.end_tool()
    return h
def check(kind, cur, exp, name, last=None, tol=1e-6):
    h = snap(kind, cur, last)
    good = h is not None and h[2] == kind and math.dist(h[:2], exp) < tol
    ok(good, f"{kind:8s} {name}: {None if h is None else (round(h[0], 6), round(h[1], 6), h[2])} beklenen {exp}")
def clear():
    for e in list(msp): msp.delete_entity(e)

# yay: merkez (0,0) r=10, 0°→90°
clear(); msp.add_arc((0, 0), 10, 0, 90)
c45 = (10 * math.cos(math.pi / 4), 10 * math.sin(math.pi / 4))
check("orta", (c45[0] + .2, c45[1]), c45, "yayın ortası")
check("çeyrek", (0.2, 10.1), (0, 10), "yayın çeyreği")
check("merkez", (0.2, 0.1), (0, 0), "yay merkezi")
check("yakın", (c45[0] * 1.03, c45[1] * 1.03), c45, "yay üstünde en yakın (tam)")
# çember + doğru kesişimi tam
clear(); msp.add_circle((0, 0), 10); msp.add_line((-20, 3), (20, 3))
x = math.sqrt(100 - 9)
check("kesişim", (x + .1, 3.1), (x, 3), "çember-doğru kesişimi (tam)")
check("teğet", (6, 8), (6, 8), "son noktadan teğet", last=(100 / 6, 0)) if False else None
L = (20, 0); d = math.acos(10 / 20); tp = (10 * math.cos(d), 10 * math.sin(d))
check("teğet", (tp[0] + .1, tp[1] + .1), tp, "son noktadan çembere teğet", last=L)
check("dik", (10.1, .1), (10, 0), "son noktadan çembere dik", last=L)
# yay segmentli polyline (bulge 1 = yarım daire (0,0)→(10,0), merkez (5,0), üst/alt)
clear(); msp.add_lwpolyline([(0, 0, 0, 0, 1), (10, 0)], format="xyseb")
pl = msp.query("LWPOLYLINE")[0]
from ezdxf.math import bulge_to_arc
cc, a0, a1, rr = bulge_to_arc((0, 0), (10, 0), 1)
am = a0 + ((a1 - a0) % (2 * math.pi)) / 2          # pozitif bulge: saat yönü tersi → alttan geçer
mid = (cc[0] + rr * math.cos(am), cc[1] + rr * math.sin(am))
ok(abs(mid[0] - 5) < 1e-9 and abs(mid[1] + 5) < 1e-9, f"test verisi: yay alttan geçiyor {mid}")
check("orta", (mid[0] + .1, mid[1]), mid, "polyline yay segmentinin ortası")
check("merkez", (5.1, 0.1), (5, 0), "polyline yay segmentinin merkezi")
check("dik", (mid[0] + .1, mid[1] - .05), mid, "polyline yayına dik", last=(5, -20))
# elips
clear(); msp.add_ellipse((0, 0), major_axis=(20, 0), ratio=0.5)
check("merkez", (.2, .1), (0, 0), "elips merkezi")
check("çeyrek", (0.1, 10.2), (0, 10), "elips çeyreği")
# spline
clear(); msp.add_spline([(0, 0), (5, 5), (10, 0), (15, 5)])
check("uç", (15.1, 5.1), (15, 5), "spline ucu")
# blok içi
clear()
b = doc.blocks.new("KOLON"); b.add_line((0, 0), (4, 0)); b.add_circle((2, 2), 1)
msp.add_blockref("KOLON", (100, 100), dxfattribs={"rotation": 90})
check("uç", (100.1, 104.1), (100, 104), "blok içi doğru ucu (döndürülmüş)")
check("orta", (100.1, 102.1), (100, 102), "blok içi doğru ortası")
check("merkez", (98.1, 102.1), (98, 102), "blok içi çember merkezi")
check("çeyrek", (97.1, 102.1), (97, 102), "blok içi çember çeyreği")
check("ekleme", (100.1, 100.2), (100, 100), "blok ekleme noktası")
msp.add_line((90, 101), (110, 101))
check("kesişim", (100.1, 101.1), (100, 101), "blok içi doğru × dış doğru")
check("yakın", (100.3, 103), (100, 103), "blok içi doğruya en yakın")
check("dik", (100.2, 103), (100, 103), "blok içi doğruya dik", last=(120, 103))
# ölçü: tanım noktaları (nokta) ve ölçü çizgisi ucu
clear(); ed.scale = 1.0; ed.dim.scale, ed.dim.unit = 1, "mm"; ed.dim.resize(); ed.dim.tick = False; ed.assoc_on = False
for t in ("dli", "0,0", "100,0", "50,20"): w._submitted(t)
ed.end_tool()
check("nokta", (100.1, 0.1), (100, 0), "ölçü tanım noktası")
check("uç", (0.1, 20.1), (0, 20), "ölçü çizgisi ucu")
# polyline (eski POLYLINE) ve sonsuz doğru
clear(); msp.add_polyline2d([(0, 0), (10, 0), (10, 10)])
check("uç", (10.1, 0.1), (10, 0), "POLYLINE köşesi")
check("orta", (5.1, 0.1), (5, 0), "POLYLINE kenar ortası")
# ---- dik: gerçek kullanım (birden çok tür açık, tıklama yolu) ----
def click(p_):
    q = ed.snap(p_, AP)                      # fare hareketi: yakalama
    ed.point_input(q)                        # tıklama
    return q
def running(kinds):
    ed.snap_override = None; ed.osnap = True; ed.snap_kinds = set(kinds)
clear(); msp.add_line((0, 0), (100, 0)); ed.index.built = False
running({"uç", "orta", "yakın", "dik", "kesişim"})
ed.start_tool("line"); ed.point_input((30, 40))
q = ed.snap((30.2, 0.3), AP); ok(q == (30.0, 0.0) and ed.snap_hit[2] == "dik", f"sürekli dik, 'yakın' da açıkken kazanır: {ed.snap_hit}")
q = ed.snap((60, 0.2), AP); ok(ed.snap_hit[2] == "dik" and q == (30.0, 0.0), f"sürekli dik: doğrunun herhangi yerinde, en yakından önce: {ed.snap_hit}")
q = ed.snap((99.8, 0.2), AP); ok(ed.snap_hit[2] == "uç", f"imlecin dibindeki uç noktası dikten önce: {ed.snap_hit}")
ed.end_tool()
ed.start_tool("line"); ed.point_input((30, 40)); ed.snap_override = {"dik"}
q = ed.snap((60, 0.2), AP); ok(q == (30.0, 0.0), f"tek seferlik PER: nesnenin herhangi yerinde ayak {q}")
ed.end_tool(); ed.snap_override = None
# ertelenmiş dik: ilk nokta doğruya, ikinci nokta (20,50) → çizgi (20,0)-(20,50)
running({"dik"})
n0 = len(msp.query("LINE"))
ed.start_tool("line"); click((70, 0.2))
ok(getattr(ed.tool, "_defer_per", None) is not None, "ertelenmiş dik başladı")
pv = ed.tool_preview((20, 50)); ok(pv and math.dist(pv[0][0], (20, 0)) < 1e-9, f"önizleme canlı ayaktan: {pv}")
ed.snap_hit = None; ed.point_input((20, 50)); ed.end_tool()
L = [e for e in msp.query("LINE")][n0:]
ok(len(L) == 1 and math.dist((L[0].dxf.start.x, L[0].dxf.start.y), (20, 0)) < 1e-9 and math.dist((L[0].dxf.end.x, L[0].dxf.end.y), (20, 50)) < 1e-9,
   f"ertelenmiş dik çizgi: {[(tuple(l.dxf.start)[:2], tuple(l.dxf.end)[:2]) for l in L]}")
# yazılan ikinci nokta
ed.start_tool("line"); click((70, 0.2)); w._submitted("40,-30"); ed.end_tool()
L = list(msp.query("LINE"))[-1]
ok(math.dist((L.dxf.start.x, L.dxf.start.y), (40, 0)) < 1e-9, f"yazılan koordinatla ertelenmiş dik: {tuple(L.dxf.start)[:2]}")
# çembere ertelenmiş dik: ikinci nokta (30,0) → başlangıç (10,0) [merkez (0,0) r 10]
clear(); msp.add_circle((0, 0), 10); ed.index.built = False
ed.start_tool("line"); click((0.1, 10.2)); ed.snap_hit = None; ed.point_input((30, 0)); ed.end_tool()
L = list(msp.query("LINE"))[-1]
ok(math.dist((L.dxf.start.x, L.dxf.start.y), (10, 0)) < 1e-9, f"çembere ertelenmiş dik: {tuple(L.dxf.start)[:2]}")
# polyline
clear(); msp.add_line((0, 0), (100, 0)); ed.index.built = False
ed.start_tool("pline"); click((50, 0.2)); ed.snap_hit = None; ed.point_input((80, 30)); ed.point_input((90, 60)); ed.tool.on_enter()
P = msp.query("LWPOLYLINE")[0]; v = [tuple(x[:2]) for x in P.get_points("xy")]
ok(math.dist(v[0], (80, 0)) < 1e-9, f"polyline ertelenmiş dik: {v}")
# ayak nesne dışında: tıklanan nokta kalır, ileti
msgs = []; ed.message.connect(msgs.append)
ed.start_tool("line"); click((90, 0.2)); ed.snap_hit = None; ed.point_input((150, 40)); ed.end_tool()
L = list(msp.query("LINE"))[-1]
ok(math.dist((L.dxf.start.x, L.dxf.start.y), (90, 0)) < 1e-9 and any("dışında" in m for m in msgs), "ayak dışarıda: tıklanan nokta + ileti")
# dik kapalıyken ertelenmiş dik yok
running({"yakın"}); ed.start_tool("line"); click((50, 0.2)); ok(getattr(ed.tool, "_defer_per", None) is None, "dik kapalı: erteleme yok"); ed.end_tool()
# ---- teğet: gerçek kullanım ----
clear(); msp.add_circle((0, 0), 10); ed.index.built = False
d_ = math.acos(10 / 20); TP = (10 * math.cos(d_), 10 * math.sin(d_))
running({"teğet", "yakın", "çeyrek", "merkez"})
ed.start_tool("line"); ed.point_input((20, 0))
ed.snap((TP[0] + .2, TP[1] + .2), AP); ok(ed.snap_hit and ed.snap_hit[2] == "teğet", f"sürekli teğet, teğet noktası yakınında: {ed.snap_hit}")
q = ed.snap((-7.1, 7.0), AP); ok(ed.snap_hit and ed.snap_hit[2] == "teğet" and math.dist(q, TP) < 1e-9, f"sürekli teğet: çemberin herhangi yerinde {ed.snap_hit}")
q = ed.snap((7.1, -7.0), AP); ok(ed.snap_hit and math.dist(q, (TP[0], -TP[1])) < 1e-9, f"imlece yakın olan teğet (alt) seçilir {ed.snap_hit}")
q = ed.snap((0.1, 9.95), AP); ok(ed.snap_hit and ed.snap_hit[2] == "çeyrek", f"imlecin dibindeki çeyrek teğetten önce: {ed.snap_hit}")
ed.snap_override = {"teğet"}; q = ed.snap((-9.9, 1), AP)
ok(ed.snap_hit and ed.snap_hit[2] == "teğet" and math.dist(q, TP) < 1e-9, f"tek seferlik TAN: çemberin herhangi yerinde {ed.snap_hit}")
ed.end_tool(); ed.snap_override = None
# ertelenmiş teğet: ilk nokta çemberin üst-sağına, ikinci (20,0) → başlangıç (5, 8.66)
running({"teğet"})
ed.start_tool("line"); click((7.2, 7.1))
ok(getattr(ed.tool, "_defer_per", {}) and ed.tool._defer_per["kind"] == "teğet", "ertelenmiş teğet başladı")
pv = ed.tool_preview((20, 0)); ok(pv and math.dist(pv[0][0], TP) < 1e-9, f"önizleme teğet noktasından: {pv and pv[0][0]}")
ed.snap_hit = None; ed.point_input((20, 0)); ed.end_tool()
L = list(msp.query("LINE"))[-1]
ok(math.dist((L.dxf.start.x, L.dxf.start.y), TP) < 1e-9, f"ertelenmiş teğet çizgi başlangıcı {tuple(L.dxf.start)[:2]}")
# alttan tıklanırsa alttaki teğet
ed.start_tool("line"); click((7.2, -7.1)); ed.snap_hit = None; ed.point_input((20, 0)); ed.end_tool()
L = list(msp.query("LINE"))[-1]
ok(math.dist((L.dxf.start.x, L.dxf.start.y), (TP[0], -TP[1])) < 1e-9, "tıklanan tarafa göre alt teğet")
# nokta çemberin içinde: ileti
msgs.clear(); ed.start_tool("line"); click((7.2, 7.1)); ed.snap_hit = None; ed.point_input((2, 1)); ed.end_tool()
ok(any("içinde" in m for m in msgs), "çemberin içinden teğet yok iletisi")
# iki çembere ortak teğet: (0,0) r10 ve (50,0) r10 → dış teğet y=10: (0,10)-(50,10)
msp.add_circle((50, 0), 10); ed.index.built = False
ed.start_tool("line"); click((1, 9.95)); click((49, 9.95)); ed.end_tool()
L = list(msp.query("LINE"))[-1]
ok(math.dist((L.dxf.start.x, L.dxf.start.y), (0, 10)) < 1e-9 and math.dist((L.dxf.end.x, L.dxf.end.y), (50, 10)) < 1e-9,
   f"ortak dış teğet: {tuple(L.dxf.start)[:2]} → {tuple(L.dxf.end)[:2]}")
ed.start_tool("line"); click((3, 9.5)); click((47, -9.5)); ed.end_tool()
L = list(msp.query("LINE"))[-1]; a_, b_ = (L.dxf.start.x, L.dxf.start.y), (L.dxf.end.x, L.dxf.end.y)
ok(abs(math.dist(a_, (0, 0)) - 10) < 1e-9 and abs(math.dist(b_, (50, 0)) - 10) < 1e-9 and a_[1] > 0 > b_[1]
   and abs((a_[0] * (b_[0] - a_[0]) + a_[1] * (b_[1] - a_[1]))) < 1e-6, f"ortak iç (çapraz) teğet: {a_} → {b_}")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
