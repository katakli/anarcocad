import os, sys, re
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import publish
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.model_editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
msp.add_line((0, 0), (1000, 0)); msp.add_circle((500, 300), 200); ed.index.built = False
a = doc.layouts.new("Pafta A3"); a.page_setup(size=(420, 297), margins=(0, 0, 0, 0), units="mm"); a.add_line((10, 10), (400, 280))
b = doc.layouts.new("Pafta A4"); b.page_setup(size=(297, 210), margins=(0, 0, 0, 0), units="mm"); b.add_circle((100, 100), 50)
p = os.path.join(tempfile.mkdtemp(), "p.pdf")
n = publish.publish_pdf(ed, p, ["Pafta A3", "Pafta A4"], include_model=True)
data = open(p, "rb").read()
pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
ok(n == 3 and pages == 3, f"3 sayfa yazıldı (pdf'te {pages})")
boxes = re.findall(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", data)
sz = [(round(float(x) / 72 * 25.4), round(float(y) / 72 * 25.4)) for x, y in boxes]
ok((420, 297) in sz and (297, 210) in sz, f"sayfa boyutları farklı: {sz}")
ok(publish.publish_pdf(ed, p, [], False) == 0, "boş seçim: 0 sayfa")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
