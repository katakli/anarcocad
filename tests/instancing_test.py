"""Blok örnekleme (view.CadFrontend) ve toplayan oynatıcı: örneklemeli çizim örneklemesizle aynı olmalı.
Dönük, yansıtılmış, ölçekli, iç içe, BYBLOCK renkli, 0 katmanlı, nitelikli kopyalar; yansıtılmış bloktaki sık desenli tarama."""
import os, sys, tempfile, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication, QGraphicsScene
import ezdxf
from ezdxf.addons.drawing import RenderContext
from ezdxf.addons.drawing.recorder import Recorder
from ezdxf.addons.drawing.config import Configuration
from cadapp import view as V

app = QApplication([])
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

doc = ezdxf.new(setup=True)
doc.layers.add("KIRMIZI", color=1); doc.layers.add("MAVI", color=5)
inner = doc.blocks.new("IC")
inner.add_circle((0, 0), 0.5, dxfattribs={"color": 0})                   # BYBLOCK renk
inner.add_line((0, 0), (1, 1), dxfattribs={"linetype": "DASHED"})
blk = doc.blocks.new("DIS")
blk.add_line((0, 0), (10, 0), dxfattribs={"layer": "0"})                  # 0 katmanı: kopyanın katmanını alır
blk.add_lwpolyline([(0, 0), (10, 0), (10, 5), (0, 5)], close=True, dxfattribs={"color": 0})
blk.add_text("ABC", height=1, dxfattribs={"insert": (1, 1)})
blk.add_blockref("IC", (5, 2.5))
h = blk.add_hatch(color=3); h.set_pattern_fill("ANSI31", scale=0.0005)    # çok sık: düz dolguya düşer
h.paths.add_polyline_path([(6, 1), (9, 1), (9, 4), (6, 4)], is_closed=True)
blk.add_attdef("NO", (0, -1), dxfattribs={"height": 0.5})
msp = doc.modelspace()
for i, (rot, sx, lay, col) in enumerate([(0, 1, "KIRMIZI", 256), (30, 1, "KIRMIZI", 256), (90, 1, "MAVI", 256),
                                         (45, -1, "KIRMIZI", 256), (200, -1, "KIRMIZI", 256), (10, 2, "KIRMIZI", 2), (77, 1, "MAVI", 0)]):
    r = msp.add_blockref("DIS", (100 + 30 * i, 50 + 7 * i), dxfattribs={"rotation": rot, "xscale": sx, "yscale": abs(sx), "layer": lay, "color": col})
    r.add_auto_attribs({"NO": f"K{i}"})
# iç içe: DIS'i içeren bir blok, iki kez (biri yansıtılmış)
top = doc.blocks.new("UST"); top.add_blockref("DIS", (0, 0)); top.add_blockref("DIS", (20, 0), dxfattribs={"rotation": 90})
msp.add_blockref("UST", (400, 0)); msp.add_blockref("UST", (400, 100), dxfattribs={"xscale": -1})

cfg = Configuration(min_hatch_line_distance=0.01)
out = {}
for mode in (False, True):
    V.INSTANCING = mode
    rec = Recorder(); fe = V.CadFrontend(RenderContext(doc), rec, cfg); fe.draw_layout(msp)
    out[mode] = (rec, fe.inst_stats)
a, b = out[False][0], out[True][0]
ok(out[True][1][1] >= 4, f"kayıttan kopyalanan blok sayısı: {out[True][1]} (çizilen, kopyalanan)")
ok(len(a.records) == len(b.records), f"kayıt sayısı aynı ({len(a.records)} / {len(b.records)})")
from ezdxf.math import BoundingBox2d
def real_bbox(r):
    """Eğriler kontrol noktalarıyla değil, inceltilmiş gerçek noktalarla (dönük dairede Bézier bölümü farklı başlar)."""
    if hasattr(r, "path"):
        return BoundingBox2d(r.path.flattening(1e-4)) if len(r.path) else BoundingBox2d()
    if hasattr(r, "paths"):
        bb = BoundingBox2d()
        for p in r.paths:
            if len(p): bb.extend(p.flattening(1e-4))
        return bb
    return r.bbox()
worst, props_ok = 0.0, True
for r1, r2 in zip(a.records, b.records):
    b1, b2 = real_bbox(r1), real_bbox(r2)
    if b1.has_data:
        worst = max(worst, max(abs(b1.extmin.x - b2.extmin.x), abs(b1.extmin.y - b2.extmin.y), abs(b1.extmax.x - b2.extmax.x), abs(b1.extmax.y - b2.extmax.y)))
    props_ok &= a.properties[r1.property_hash][:4] == b.properties[r2.property_hash][:4] and r1.handle == r2.handle
ok(worst < 1e-3, f"tüm kayıtlar aynı yerde (en büyük fark {worst:.2e})")
ok(props_ok, "renk/katman/kalınlık ve nesne tutamağı aynı")

# yansıtılmış bloktaki sık desenli tarama: çizim alanının içinde kalmalı (ezdxf'te eksi x'e düşüyordu)
xs = [r.bbox().extmin.x for r in b.records if r.bbox().has_data]
ok(min(xs) > 0, f"hiçbir parça eksi x'e düşmedi (en küçük x {min(xs):.1f})")

# toplayan oynatıcı: az öğe, her öğe doğru nesneye bağlı
from ezdxf.addons.drawing.pyqt import PyQtPlaybackBackend
class OldPlay(PyQtPlaybackBackend):            # önceki oynatıcı (toplamasız)
    def __init__(self, scene, d):
        super().__init__(scene); self._db = d.entitydb
    def set_item_data(self, item, h):
        e = self._db.get(h); item.setData(V.KEY_ROLE, id(e) if e is not None else None)
sc0 = QGraphicsScene(); a.player().replay(OldPlay(sc0, doc))
sc = QGraphicsScene(); b.player().replay(V.CadPlayBackend(sc, doc))
keys0 = {it.data(V.KEY_ROLE) for it in sc0.items()}
keys = {it.data(V.KEY_ROLE) for it in sc.items()}
ok(keys == keys0, f"öğeler aynı nesnelere bağlı ({len(keys)} nesne)")
ok(sc.itemsBoundingRect() == sc0.itemsBoundingRect(), "sahne kapsamı aynı")
ok(len(sc.items()) < len(b.records), f"çizgiler toplandı: {len(b.records)} kayıt → {len(sc.items())} öğe")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
