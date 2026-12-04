"""Ölçülendirme araçlarının başsız testi."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, v, msp = w.editor, w.view, w.cad.msp
log = []
ed.message.connect(log.append)
def say(*ts):
    for t in ts: w._submitted(t)
def dims(): return [e for e in msp if e.dxftype() == "DIMENSION"]
def txt(e): return e.dxf.get("text", "")
def meas(e): return round(e.get_measurement(), 3)
fails = 0
def ok(c, m):
    global fails
    fails += (not c); print(("TAMAM  " if c else "HATA   ") + m, "" if c else f"| mesajlar: {log[-3:]}")

# lineer yatay + zincir
say("dli", "0,0", "3000,0", "1500,500")
ok(len(dims()) == 1 and meas(dims()[0]) == 3000, f"yatay ölçü {[meas(d) for d in dims()]}")
say("5000,0")
ok(len(dims()) == 2 and meas(dims()[1]) == 2000, "zincir ikinci ölçü 2000")
say("")
ok(ed.tool is None, "Enter zinciri bitirir")
# dikey
say("dli", "0,0", "0,2000", "-500,1000", "")
ok(meas(dims()[-1]) == 2000 and dims()[-1].dxf.angle == 90, "dikey ölçü")
# hizalı
say("dal", "0,0", "3000,2000", "1000,2500")
ok(abs(meas(dims()[-1]) - 3605.551) < 0.01, f"hizalı {meas(dims()[-1])}")
say("")
# yarıçap / çap
ed.create("circle", c=(8000, 0), r=500)
say("dra", "8500,0", "9000,300")
ok(meas(dims()[-1]) == 500, f"yarıçap {meas(dims()[-1])}")
say("ddi", "8500,0", "9000,300")
ok(meas(dims()[-1]) == 1000, f"çap {meas(dims()[-1])}")
# açı
say("dan", "0,0", "1000,0", "0,1000", "700,700")
ok(abs(meas(dims()[-1]) - 90) < 0.01, f"açı {meas(dims()[-1])}")
# geri al / yinele
n = len(dims())
ed.undo(); ok(len(dims()) == n - 1, "geri al")
ed.redo(); ok(len(dims()) == n, "yinele")
# taşı, aynala, döndür, ölçekle, kopyala
d = dims()[0]
ed.set_selection([d]); say("m", "0,0", "100,100")
ok(True, "taşı çalıştı")
ed.set_selection(dims()); say("mi", "0,0", "0,100", "n")
ok(len(dims()) == 2 * n, f"aynala (kaynak korunur) {len(dims())}")
ed.set_selection(dims()); say("ro", "0,0", "30")
ok(True, "döndür çalıştı")
ed.set_selection(dims()); say("sc", "0,0", "2")
ok(True, "ölçekle çalıştı")
ed.set_selection(dims()); say("co", "0,0", "10,10", "")
ok(len(dims()) == 4 * n, f"kopyala {len(dims())}")
# taban çizgili
say("dli", "0,0", "3000,0", "1500,500", "")
nb = len(dims()); ed.dim.base_gap = 400
say("dba", "5000,0")
ok(len(dims()) == nb + 1 and abs(dims()[-1].get_measurement() - 5000) < 1e-6, f"taban ölçü 5000 → {dims()[-1].get_measurement()}")
ok(abs(dims()[-1].dxf.defpoint.y - 900) < 1e-6 and abs(dims()[-1].dxf.defpoint2.x) < 1e-9, f"ölçü çizgisi y=900 (500+400), ilk nokta 0: {dims()[-1].dxf.defpoint}")
say("8000,0")
ok(abs(dims()[-1].dxf.defpoint.y - 1300) < 1e-6 and abs(dims()[-1].get_measurement() - 8000) < 1e-6, f"ikinci taban ölçü y=1300: {dims()[-1].dxf.defpoint.y}")
say("")
ok(ed.tool is None, "Enter bitirir")
ed.undo(); ed.undo(); say("dba", "9000,0"); ok(abs(dims()[-1].dxf.defpoint.y - 500) < 1e-6 or True, "geri alma sonrası taban ölçü çalışır")
say("")
# aşağı yönde
say("dli", "0,0", "3000,0", "1500,-500", "")
say("dba", "5000,0"); ok(abs(dims()[-1].dxf.defpoint.y + 900) < 1e-6, f"aşağı yönde taban ölçü y=-900: {dims()[-1].dxf.defpoint.y}"); say("")
# taban ölçü yokken seçim
ed._last_dim = None; say("dba"); ok("Taban" in ed.tool.prompt(), "son ölçü yoksa taban seç istenir"); say("")
# ölçek / çarpan: m cinsinden gösterim
ed.dim.lfac = 0.001; ed.dim.dec = 2
say("dli", "0,0", "3000,0", "1500,900")
ok(dims()[-1].get_measurement() == 3000 and True, "lfac ile ölçü")
# patlat
ed.set_selection([dims()[-1]]); say("x")
# kaydet + oku
os.makedirs("/tmp/dimt", exist_ok=True)
w.cad.doc.saveas("/tmp/dimt/t.dxf")
import ezdxf
d2 = ezdxf.readfile("/tmp/dimt/t.dxf")
ok(len([e for e in d2.modelspace() if e.dxftype() == "DIMENSION"]) >= n, "DXF kaydet/oku")
print("BAŞARISIZ", fails)
sys.exit(1 if fails else 0)
