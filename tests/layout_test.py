"""Düzen (paper space): sekmeler, salt okunur görünüm, düzen yazdırma (örnek dosyalarla)."""
import os, sys, subprocess, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.printdialog import PrintDialog
from cadapp import printing as P, layouts
tmp = tempfile.mkdtemp(prefix="cadlay_")
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
src = sys.argv[1] if len(sys.argv) > 1 else "/home/kayin/İndirilenler/sample1.dwg"
w.open_path(src); app.processEvents()
names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
ok(len(names) >= 2 and names[0] == "Model" and w.tabs.isVisible(), f"sekmeler: {names}")
ed = w.editor; nmodel = len(w.cad.msp)
w.tabs.setCurrentIndex(1); app.processEvents()
ok(w.view.layout_name == names[1] and w.view.editor is not None and w.view.editor.paper, "düzen sekmesinde paper space editörü")
lo = w.cad.doc.layouts.get(names[1]); info = layouts.paper_info(lo)
print("  bilgi:", info)
n_items = len(w.view.scene().items()); ok(n_items > 5, f"düzen sahnesi çizildi ({n_items} öğe)")
w.view.grab().save(os.path.join(tmp, "layout.png")); print("  ekran:", os.path.join(tmp, "layout.png"))
w._submitted("line"); ok(len(w.cad.msp) == nmodel and ed.tool is None, "düzende komut çalışmaz")
# yazdır
s = P.PrintSettings("mm"); d = PrintDialog(w, s, names[1]); d.show(); app.processEvents(); d._refresh()
ok(d.go.isEnabled(), "düzen yazdırma penceresi hazır")
lay = d._lay; ok(abs(lay["page"][0] * lay["page"][1] - info["page"][0] * info["page"][1]) < 1, f"kâğıt {lay['page']}")
d.grab().save(os.path.join(tmp, "dlg.png")); print("  pencere:", os.path.join(tmp, "dlg.png"))
pdf = os.path.join(tmp, "l.pdf")
P.print_to(P.make_printer(s, pdf, lay), d._ps, d._win, lay, s)
inf = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
print("  ", [l for l in inf.splitlines() if "Page size" in l])
subprocess.run(["pdftoppm", "-r", "40", "-png", "-singlefile", pdf, os.path.join(tmp, "p")], check=True); print("  pdf:", os.path.join(tmp, "p.png"))
w.tabs.setCurrentIndex(0); app.processEvents()
ok(w.view.layout_name is None and w.view.editor is not None, "Model'e dönünce editör açık")
ed.create("line", a=(0, 0), b=(1, 1)); ok(len(w.cad.msp) == nmodel + 1, "model düzenlenebilir")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
