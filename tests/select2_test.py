"""Seçim: dolu tarama içi, döndürülmüş yazı, döngü, üstteki nesne, çit, WP/CP, kapalı katmandaki blok içeriği."""
import os, sys, math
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
ed.scale = 1.0

# dolu tarama: iç tıklanır; desen taramada değil
h = msp.add_hatch(color=1); h.set_solid_fill(); h.paths.add_polyline_path([(0, 0), (10, 0), (10, 10), (0, 10)], is_closed=True)
ed.index.built = False
ok(ed.pick((5, 5), 0.2) is h, "düz tarama içinden seçildi")
ok(ed.pick((20, 20), 0.2) is None, "dışı seçmez")
# ada (delik): adanın içi seçmez
h2 = msp.add_hatch(color=2); h2.set_solid_fill()
h2.paths.add_polyline_path([(30, 0), (50, 0), (50, 20), (30, 20)], is_closed=True)
h2.paths.add_polyline_path([(36, 6), (44, 6), (44, 14), (36, 14)], is_closed=True)
ed.index.built = False
ok(ed.pick((32, 3), 0.2) is h2, "ada: halka kısmı seçilir")
ok(ed.pick((40, 10), 0.2) is None, "ada: delik içi seçilmez")

# döndürülmüş yazı: kutu yazıyla döner
t = msp.add_text("ABCDEFGHIJ", height=2, dxfattribs={"insert": (100, 0), "rotation": 90})
ed.index.built = False
g = ed.index.geo.get(id(t)) if ed.index.geo else None
ed.ensure_index(); g = ed.index.geo[id(t)][1]
ok(g.bbox[2] - g.bbox[0] < g.bbox[3] - g.bbox[1], f"90° yazının kutusu dik: {tuple(round(v,1) for v in g.bbox)}")
ok(ed.pick((99, 6), 0.1) is t, "yazı içinden (dikey) seçildi")
ok(ed.pick((106, 1), 0.1) is None, "yazının yatay olsaydı kapladığı yer boş")

# seçim döngüsü ve üstteki nesne
a = msp.add_line((200, 0), (210, 0)); b = msp.add_line((200, 0.05), (210, 0.05))
ed.index.built = False
ed.pick_top = False
first = ed.pick((205, 0.01), 0.2)
ed.pick_top = True
top = ed.pick((205, 0.01), 0.2)
ok(top is b, "pick_top: sonra çizilen seçildi")
ed.pick_top = False
c1 = ed.cycle_pick((205, 0.01), 0.2); c2 = ed.cycle_pick((205, 0.01), 0.2); c3 = ed.cycle_pick((205, 0.01), 0.2)
ok({id(c1), id(c2)} == {id(a), id(b)} and c3 is c1, "döngü iki nesne arasında gidip geliyor")

# çit
l1 = msp.add_line((300, 0), (300, 10)); l2 = msp.add_line((310, 0), (310, 10)); l3 = msp.add_line((320, 0), (320, 10))
ed.index.built = False
got = ed.select_fence([(295, 5), (312, 5)])
ok(set(map(id, got)) == {id(l1), id(l2)}, f"çit iki çizgiyi seçti ({len(got)})")
# WP / CP
poly = [(298, -1), (312, -1), (312, 11), (298, 11)]
ok(set(map(id, ed.select_polygon(poly, False))) == {id(l1), id(l2)}, "WP: tamamen içindekiler")
cp = [(305, 4), (325, 4), (325, 6), (305, 6)]
ok(set(map(id, ed.select_polygon(cp, True))) == {id(l2), id(l3)}, "CP: değenler")
ok(not ed.select_polygon(cp, False), "WP: kısmen içeride olanı almaz")

# yazılı mod: araç seçerken F
ed.set_selection([]); say("m"); ed.tool.selecting
say("f", "295,5", "312,5", "")
ok(len(ed.selection) == 2, f"yazılı F: {len(ed.selection)} nesne seçili"); ed.end_tool()

# kapalı katmandaki blok içeriği seçilmez
doc.layers.add("GIZLI")
blk = doc.blocks.new("TB"); blk.add_line((0, 0), (10, 0), dxfattribs={"layer": "GIZLI"}); blk.add_line((0, 5), (10, 5))
ins = msp.add_blockref("TB", (400, 0))
doc.layers.get("GIZLI").off()
ed.index.built = False
ok(ed.pick((405, 0), 0.2) is None, "kapalı katmandaki blok çizgisi seçmez")
ok(ed.pick((405, 5), 0.2) is ins, "açık çizgi seçer")
# desenli tarama: desen çizgisine tıklanınca seçilir (sınır çoklu çizginin altında kalsa bile)
pl = msp.add_lwpolyline([(500, 0), (520, 0), (520, 20), (500, 20)], close=True)
hp = msp.add_hatch(color=3); hp.set_pattern_fill("ANSI31", scale=1.0)
hp.paths.add_polyline_path([(500, 0), (520, 0), (520, 20), (500, 20)], is_closed=True)
ed.index.built = False; ed.ensure_index()
gp = ed.index.geo[id(hp)][1]
ok(len(gp.pattern) > 5, f"desen çizgileri hesaplandı ({len(gp.pattern)})")
a_, b_ = gp.pattern[len(gp.pattern) // 2]
mid = ((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2)
ok(ed.pick(mid, 0.1) is hp, "desen çizgisine tıklayınca tarama seçildi")
ok(gp.touches((mid[0] - 0.05, mid[1] - 0.05, mid[0] + 0.05, mid[1] + 0.05)), "değen pencere desen çizgisinde taramayı alır")
# çok sık desen: içi dolu sayılır
hd = msp.add_hatch(color=4); hd.set_pattern_fill("ANSI31", scale=0.001)
hd.paths.add_polyline_path([(600, 0), (620, 0), (620, 20), (600, 20)], is_closed=True)
ed.index.built = False
ok(ed.pick((610, 10), 0.01) is hd, "çok sık desen: içinden seçilir")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
