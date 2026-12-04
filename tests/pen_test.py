"""Kalem tablosu: renge göre baskı rengi/kalınlığı, kaydet/yükle, PDF."""
import os, sys, subprocess, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from cadapp.main_window import MainWindow
from cadapp import printing as P, pentable
from cadapp.printdialog import PrintDialog
tmp = tempfile.mkdtemp(prefix="cadpen_")
pentable.PEN_DIR = type(pentable.PEN_DIR)(tmp) / "pens"
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
ed = w.editor; fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ed.cur_color = ("aci", 1); ed.create("line", a=(0, 0), b=(10000, 0))
ed.cur_color = ("aci", 3); ed.create("line", a=(0, 1000), b=(10000, 1000))
ed.cur_color = ("aci", 5); ed.create("circle", c=(5000, 3000), r=500)
s = P.PrintSettings("mm"); win = (-100, -100, 10100, 4000); s.window = win; s.scale = "1:100"; s.area = "window"
ents = P.collect(ed, win, s)
ps = P.PrintScene(w.cad.doc, ents, False)
ok(set(ps.used_acis()) >= {1, 3, 5}, f"kullanılan renkler: {ps.used_acis()}")
t = pentable.PenTable("T", {1: ("#000000", 0.5), 3: ("#0000ff", None)}, (None, 0.1))
ps.pens = t; ps.set_dpi(254, True)
cols = {pentable.aci_of(it.pen().color()) if False else it.pen().color().name(): it.pen().widthF() for it, _ in ps.items}
ok(any(c == "#000000" and abs(wd - 5.0) < 1e-6 for c, wd in cols.items()), f"ACI1 → siyah 0,5 mm (254 dpi=5 px): {cols}")
ok("#0000ff" in cols, "ACI3 → mavi")
ok(any(abs(it.pen().widthF() - 1.0) < 1e-6 for it, _ in ps.items), "tabloda olmayan renk varsayılan 0,1 mm")
ps.pens = None; ps.set_dpi(254, True)
ok(any(it.pen().color().name() == "#ff0000" for it, _ in ps.items), "tablo kaldırılınca asıl renkler geri gelir")
# kaydet / yükle
p = t.save(); t2 = pentable.PenTable.load(p)
ok(t2.entries == t.entries and t2.default == t.default, "kaydet/yükle aynı")
ok(any(x.name == "T" for x in pentable.available()), "kayıtlı tablo listede")
# PDF: tüm renkleri siyaha eşleyen hazır tablo
ps.pens = pentable.presets()[0]
lay = P.layout(win, s); pdf = os.path.join(tmp, "a.pdf"); P.print_to(P.make_printer(s, pdf, lay), ps, win, lay, s)
subprocess.run(["pdftoppm", "-r", "50", "-png", "-singlefile", pdf, os.path.join(tmp, "a")], check=True)
img = QImage(os.path.join(tmp, "a.png")); colored = 0
for x in range(0, img.width(), 2):
    for y in range(0, img.height(), 2):
        c = img.pixelColor(x, y)
        if max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue()) > 40: colored += 1
ok(colored == 0, f"siyah tablo: renkli piksel yok ({colored})")
# pencere
d = PrintDialog(w, ed, w.view if hasattr(w, "view") else None) if False else None
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
