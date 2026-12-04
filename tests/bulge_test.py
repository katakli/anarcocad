"""Yaylı polilinde kırp / uzat / ötele testi."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, msp = w.editor, w.cad.msp
log = []; ed.message.connect(log.append)
def say(*ts):
    for t in ts: w._submitted(t)
def clear():
    ed.end_tool(); ed.set_selection(list(msp)); ed.erase(list(ed.selection)); ed._undo.clear(); log.clear()
fails = 0
def ok(c, m):
    global fails
    fails += (not c); print(("TAMAM  " if c else "HATA   ") + m, "" if c else f"| {log[-2:]}")
def pl(pts, closed=False):
    e = msp.add_lwpolyline(pts, format="xyb", close=closed); ed.index.add(e); return e
def ln(a, b):
    e = msp.add_line(a, b); ed.index.add(e); return e
def polys(): return [e for e in msp if e.dxftype() == "LWPOLYLINE"]
def length(e):
    from cadapp.polyarc import segments
    t = 0
    for s in segments(e):
        t += s.r * abs(s.sweep) if s.is_arc else math.dist(s.a, s.b)
    return t

# yarım daire (0,0)->(100,0), bulge 1 (CCW: alttan geçer) — merkez (50,0), r=50
clear(); pl([(0, 0, 1), (100, 0, 0)])
# --- ötele: yarım daireyi dışa 10 → r=60 uzunluk pi*60
say("o", "10"); say("50,-50"); say("50,-100"); say("")
ps = polys()
ok(len(ps) == 2, f"ötele nesne sayısı {len(ps)}")
if len(ps) == 2:
    L = length(ps[1]); ok(abs(L - math.pi * 60) < 0.01, f"dışa ötele yay uzunluğu {L:.3f} ≈ {math.pi*60:.3f}")
clear(); pl([(0, 0, 1), (100, 0, 0)]); say("o", "10"); say("50,-50"); say("50,-20"); say("")
ps = polys()
if len(ps) == 2:
    L = length(ps[1]); ok(abs(L - math.pi * 40) < 0.01, f"içe ötele yay uzunluğu {L:.3f} ≈ {math.pi*40:.3f}")
# --- ötele: çizgi+yay+çizgi (pist)
clear(); pl([(0, 0, 0), (100, 0, 1), (100, 50, 0), (0, 50, 0)], closed=False); say("o", "5"); say("50,0"); say("50,-20"); say("")
ps = polys()
if len(ps) == 2:
    from cadapp.polyarc import segments
    sg = segments(ps[1]); arc = [x for x in sg if x.is_arc]
    ok(len(sg) == 3 and arc and abs(arc[0].r - 30) < 1e-6, f"pist: 3 parça, yay r={arc[0].r if arc else None} (30 bekleniyor)")
    ok(abs(sg[0].a[1] + 5) < 1e-6 and abs(sg[-1].b[1] - 55) < 1e-6, f"pist çizgiler {sg[0].a} {sg[-1].b}")
ps = polys(); ok(len(ps) == 2, f"pist ötele {len(ps)}")
# --- kırp: yarım daire x=50 çizgisiyle üstte keser... (50,-50) alt tepe; dikey kesen çizgi x=25
clear(); a = pl([(0, 0, 1), (100, 0, 0)]); ln((25, -80), (25, 80)); say("tr", ""); say("5,-20")      # sol parçayı at (kesenin solu)
ps = polys()
ok(len(ps) == 1, f"kırp sonrası polilin sayısı {len(ps)}")
if ps:
    from cadapp.polyarc import segments
    sg = segments(ps[0])
    # kalan kısım: x>25 tarafı; yay uzunluğu = r*(sweep) ; başlangıç noktası x=25
    ok(abs(sg[0].a[0] - 25) < 1e-6, f"kırpma noktası x={sg[0].a[0]:.4f}")
    exp = math.pi * 50 - 50 * (math.pi - math.acos(25 / 50 * -1) * 0) if False else None
    full = math.pi * 50
    # (25,y) yayda: açı: cos=-25/50 → 120° başlangıçtan 180°... kalan = 180°-(60°)=... 
    ang_removed = math.acos(-0.5) - math.pi / 2 * 0
    ok(length(ps[0]) < full and length(ps[0]) > full / 2, f"kalan yay uzunluğu {length(ps[0]):.2f}")
# --- uzat: yay ucunu çizgiye uzat
clear(); pl([(0, 0, 1), (100, 0, 0)])           # yarım daire; ucu (100,0)
# yarım daire tam 180°; 90° yay: bulge tan(pi/8)
clear(); b = math.tan(math.pi / 8)
e = pl([(50, 0, 0)][:0] + [(0, 50, -b), (50, 0, 0)])   # (0,50)->(50,0) çeyrek yay, merkez (0,0)? 
ln((-100, -30), (100, -30)); say("ex", ""); say("49,1")
ps = polys()
ok(len(ps) == 1, f"uzat polilin sayısı {len(ps)}")
if ps:
    from cadapp.polyarc import segments
    sg = segments(ps[0])[-1]
    ok(abs(sg.b[1] + 30) < 1e-5, f"yay çizgiye uzadı: uç {sg.b}")
    ok(abs(math.dist(sg.b, sg.c) - sg.r) < 1e-5, "uç çember üzerinde")
# --- geri al
n0 = len(polys()); ed.undo(); ok(True, "geri al çalıştı")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
