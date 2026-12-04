import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["HOME"] = tempfile.mkdtemp()
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed, v = w.editor, w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
msp = ed.cad.msp
ed.create("line", a=(0, 0), b=(100, 0)); ed.create("circle", c=(50, 50), r=10); v.fit(); app.processEvents()
ext0 = v.sceneRect()
w._submitted("xl"); w._submitted("h"); ed.tool.on_point((0, 70)); w._submitted("")
w._submitted("xl"); ed.tool.on_point((20, -30)); ed.tool.on_point((20, 90)); ed.tool.on_point((70, 90)); w._submitted("")
w._submitted("ray"); ed.tool.on_point((0, 0)); ed.tool.on_point((1, 1)); w._submitted("")
w._submitted("xl"); w._submitted("a"); ed.tool.on_point((0, 20)); w._submitted("30"); w._submitted("")
types = [e.dxftype() for e in msp]
ok(types.count("XLINE") == 4 and types.count("RAY") == 1, f"oluşturuldu {types}")
x = [e for e in msp if e.dxftype() == "XLINE"]
ok(abs(x[0].dxf.unit_vector.y) < 1e-9 and abs(x[1].dxf.unit_vector.x) < 1e-9, "H yatay, 2 nokta düşey")
import math
ok(abs(x[3].dxf.unit_vector.y - 0.5) < 1e-9, "açı 30°")
ed.index.built = False; ed.ensure_index(); app.processEvents()
ok(len(ed.index.infinite) == 5, "indekste sonsuz nesneler ayrı")
ok(ed.index.size < 10, f"ızgara boyutu sonsuz nesnelerden etkilenmedi ({ed.index.size})")
v.fit(); app.processEvents()
ok(v.sceneRect().width() < 1e8, "sahne sınırı makul")
# seçme: yatay xline'a çok uzaktan tıkla
def px(x, y): return v.viewportTransform().map(QPointF(x, y)).toPoint()
ed.clear_selection(); 
r = ed.pick((-5000, 70), 3); ok(r is not None and r.dxftype() == "XLINE", "çok uzakta bile seçilebilir")
# yakalama
ed.snap_kinds = {"kesişim", "yakın"}; ed.start_tool("line"); ed.tool.pts = [(10, 10)]
r = ed.snap((20.5, 0.4), 5); print(r, ed.snap_hit)
ok(ed.snap_hit and ed.snap_hit[2] == "kesişim" and abs(r[0] - 20) < 1e-6 and abs(r[1]) < 1e-6, "xline-çizgi kesişimi yakalandı")
ed.end_tool()
# tasi
ed.set_selection([x[0]]); ed.start_tool("move"); ed.tool.on_point((0, 0)); ed.tool.on_point((0, 10)); 
ok(len([e for e in msp if e.dxftype() == "XLINE"]) == 4, "taşıma sonrası 4 xline")
ed.undo(); ok(len([e for e in msp if e.dxftype() == "XLINE"]) == 4, "geri al")
# ötele ve tutamak
n0 = len(msp); ed.clear_selection()
w._submitted("o"); w._submitted("10"); ed.tool.on_point((0, 70)); ed.tool.on_point((0, 80)); w._submitted("")
hz = [e for e in msp if e.dxftype() == "XLINE" and abs(e.dxf.unit_vector.y) < 1e-9]
ok(len(hz) == 2 and sorted(round(e.dxf.start.y) for e in hz) == [70, 80], "xline ötelendi")
ed.set_selection([hz[0]]); gr = ed.get_grips(); ok(len(gr) == 1 and gr[0].kind == "move", "xline tutamağı (başlangıç)")
from cadapp import grips as G
nn = G.apply_grip(gr[0], (5, 99)); ok(abs(nn.dxf.start.x - 5) < 1e-6 and abs(nn.dxf.start.y - 99) < 1e-6, "tutamak başlangıcı taşıdı")
ed.clear_selection()
v.render_doc(ed.cad.doc); app.processEvents(); v.zoom_rect(-20, -40, 140, 100) if hasattr(v, "zoom_rect") else v.fit()
img = v.grab(); img.save("/tmp/xline.png")
# çok yakınlaştırma çökmemeli
v.scale(1e6, 1e6); app.processEvents(); v.grab()
import ezdxf
f = tempfile.mkdtemp() + "/t.dxf"; ed.cad.doc.saveas(f); d = ezdxf.readfile(f)
ok([e.dxftype() for e in d.modelspace()].count("XLINE") == 5, "DXF gidiş-dönüş")
# çizgi tipi ölçeği: kesik çizgili xline'ın desen uzunluğu LTSCALE ile orantılı
from cadapp import infinite
xl = [e for e in msp if e.dxftype() == "XLINE"][0]; xl.dxf.linetype = "DASHED"
from ezdxf.addons.drawing import RenderContext
col, wd, pat = infinite.style_of(ed.cad.doc, RenderContext(ed.cad.doc), xl, v.bg)
ok(len(pat) >= 2, f"desen okundu {pat}")
from PySide6.QtGui import QImage, QPainter
def dash_px(lts):
    ed.cad.doc.header["$LTSCALE"] = lts; v._inf_style.clear()
    from PySide6.QtGui import QTransform
    v.setTransform(QTransform(2, 0, 0, -2, 0, 0)); v.centerOn(50, 70); app.processEvents(); xl.dxf.ltscale = 1.0
    img = QImage(v.viewport().size(), QImage.Format_RGB32); img.fill(0); p = QPainter(img); ed.clear_selection(); infinite.draw(v, p, ed); p.end()
    # yatay xline'ın (y=70) ekran satırındaki renkli piksel sayısı
    yy = v.viewportTransform().map(QPointF(0, 70)).y()
    return max(sum(1 for x in range(img.width()) if img.pixelColor(x, r).lightness() > 60) for r in (int(yy) - 1, int(yy), int(yy) + 1) if 0 <= r < img.height())
ed.cad.doc.header["$LTSCALE"] = 1.0
hz = [e for e in msp if e.dxftype() == "XLINE" and abs(e.dxf.unit_vector.y) < 1e-9][0]; hz.dxf.linetype = "DASHED"
a, b = dash_px(1.0), dash_px(50.0)
ok(a != b, f"LTSCALE değişince xline deseni değişti ({a} -> {b})")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
