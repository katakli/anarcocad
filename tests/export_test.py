"""SVG / PNG dışa aktarma."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from cadapp.main_window import MainWindow
from cadapp.exportimg import export_image
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp = w.editor, w.cad.msp
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
d = tempfile.mkdtemp()
ok(export_image(ed, os.path.join(d, "bos.png")) is None, "boş çizim: None")
msp.add_line((0, 0), (100, 0), dxfattribs={"color": 1}); msp.add_circle((50, 30), 20, dxfattribs={"color": 5}); msp.add_text("Merhaba", height=5, dxfattribs={"insert": (10, 60)})
ed.index.built = False
r = export_image(ed, os.path.join(d, "a.png"), longest=800)
img = QImage(os.path.join(d, "a.png"))
ok(r and img.width() == r[0] and img.height() == r[1] and max(r) == 800, f"PNG {r}")
nonwhite = sum(1 for x in range(0, img.width(), 4) for y in range(0, img.height(), 4) if img.pixelColor(x, y).red() < 250 or img.pixelColor(x, y).blue() < 250)
ok(nonwhite > 50, f"PNG'de çizim var ({nonwhite} beyaz olmayan örnek)")
r = export_image(ed, os.path.join(d, "a.svg"), longest=800)
txt = open(os.path.join(d, "a.svg"), encoding="utf8").read()
ok("<svg" in txt and len(txt) > 500 and "path" in txt, f"SVG yazıldı ({len(txt)} bayt)")
try:
    export_image(ed, os.path.join(d, "a.bmp")); ok(False, "bmp reddedilmeli")
except ValueError:
    ok(True, "bilinmeyen uzantı reddedildi")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
