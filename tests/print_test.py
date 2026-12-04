"""Yazdırma testi: yerleşim, ölçek doğruluğu, PDF çıktısı, pencere aracı ve pencere."""
import os, sys, subprocess, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication, QFileDialog
from PySide6.QtGui import QImage
from cadapp.main_window import MainWindow
from cadapp import printing as P
from cadapp.printdialog import PrintDialog, PICK
tmp = tempfile.mkdtemp(prefix="cadprint_")
app = QApplication([]); w = MainWindow(); w.resize(1100, 700); w.show(); app.processEvents()
ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)

# --- yerleşim hesabı
s = P.PrintSettings("mm"); s.paper = "A3"; s.margin = 10; s.scale = "1:100"
lay = P.layout((0, 0, 10000, 5000), s)
ok(lay["page"] == (420, 297) and abs(lay["k"] - 0.01) < 1e-12, f"1:100 mm: k={lay['k']}, kâğıt {lay['page']}")
ok(lay["fits"] and abs(lay["size_mm"][0] - 100) < 1e-9, "100 mm genişlik kâğıda sığar")
s.scale = "1:10"; ok(not P.layout((0, 0, 10000, 5000), s)["fits"], "1:10 sığmaz")
s.scale = "fit"; lay = P.layout((0, 0, 10000, 5000), s)
ok(lay["fits"] and abs(lay["size_mm"][0] - 400) < 1e-6 and abs(lay["n"] - 25) < 1e-6, f"sığdır: 400 mm, 1:{lay['n']:.2f}")
s.unit = "m"; s.scale = "1:50"; ok(abs(P.layout((0, 0, 10, 5), s)["size_mm"][0] - 200) < 1e-6, "m birimi 1:50: 10 m = 200 mm")
s.unit = "mm"; s.paper = "A4"; s.orient = "auto"; ok(P.layout((0, 0, 100, 400), s)["page"] == (210, 297), "yüksek pencere → dikey")

# --- çizim ve PDF çıktısı
ed.create("line", a=(0, 0), b=(10000, 0)); ed.create("line", a=(10000, 0), b=(10000, 5000))
ed.create("circle", c=(5000, 2500), r=1000); ed.create("line", a=(40000, 40000), b=(41000, 40000))   # uzak nesne
say("dli", "0,0", "10000,0", "5000,-1500", "")
win = (-100, -2000, 10100, 5100)
s = P.PrintSettings("mm"); s.area = "window"; s.window = win; s.scale = "1:100"; s.paper = "A3"
lay = P.layout(win, s); ents = P.collect(ed, win, s)
ok(all(e.dxftype() != "LINE" or e.dxf.start.x < 20000 for e in ents), f"pencere dışındaki nesne alınmadı ({len(ents)} nesne)")
ps = P.PrintScene(w.cad.doc, ents, True)
pdf = os.path.join(tmp, "a.pdf"); pr = P.make_printer(s, pdf, lay); P.print_to(pr, ps, win, lay, s)
info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
ok("A3" in info and "1191 x 842" in info, "PDF A3 yatay: " + [l for l in info.splitlines() if "Page size" in l][0].strip())
subprocess.run(["pdftoppm", "-r", "100", "-png", "-singlefile", pdf, os.path.join(tmp, "a")], check=True)
img = QImage(os.path.join(tmp, "a.png")); ppm = 100 / 25.4
# daire çapı 2000 birim = 20 mm kâğıtta: dairenin ortasından yatay tarama
cx = int((lay["origin"][0] + (5000 - win[0]) * lay["k"]) * ppm); cy = int((lay["page"][1] - lay["origin"][1] - (2500 - win[1]) * lay["k"]) * ppm)
dark = [x for x in range(img.width()) if img.pixelColor(x, cy).lightness() < 128]
left = [x for x in dark if x < cx]; right = [x for x in dark if x > cx]
d_mm = (min(right) - max(left)) / ppm if left and right else -1
ok(abs(d_mm - 20) < 1.5, f"daire çapı kâğıtta ≈20 mm (ölçülen {d_mm:.1f} mm) → ölçek doğru")
ok(img.pixelColor(5, 5).lightness() > 250, "kâğıt beyaz")
# renkli
ed.set_selection(list(w.cad.msp)[:1]); 
ps2 = P.PrintScene(w.cad.doc, ents, False); ok(ps2 is not None and len(ps2.items) > 0, "renkli sahne kuruldu")
# kalınlık kapalı: tüm kalemler aynı
ps.set_dpi(300, False); ok(len({round(it.pen().widthF(), 3) for it, _ in ps.items}) == 1, "kalınlıklar kapalıyken tek kalem")

# --- pencere aracı
got = []
ed.print_window_cb = got.append
ed.start_tool("printwin"); say("0,0", "5000,3000")
ok(got == [(0, 0, 5000, 3000)] and ed.tool is None, f"pencere aracı {got}")
say("printwin")
ed.start_tool("printwin"); say("0,0", "0,500"); ok(ed.tool is not None, "sıfır genişlikli pencere reddedilir"); ed.end_tool()

# --- pencere (diyalog) akışı
w.print_cfg = None
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (os.path.join(tmp, "d.pdf"), ""))
cfg = P.PrintSettings("mm"); cfg.area = "extents"; cfg.scale = "fit"
dlg = PrintDialog(w, cfg); dlg.show(); app.processEvents(); dlg._refresh()
ok(dlg.go.isEnabled() and "Ölçek 1:" in dlg.info.text(), "diyalog: önizleme + ölçek bilgisi")
dlg._print(); ok(os.path.exists(os.path.join(tmp, "d.pdf")) and os.path.getsize(os.path.join(tmp, "d.pdf")) > 1000, "diyalogdan PDF yazıldı")
dlg2 = PrintDialog(w, P.PrintSettings("mm")); dlg2.show(); app.processEvents(); dlg2.area.setCurrentIndex(dlg2.area.findData("window")); dlg2._read(); dlg2._refresh()
ok(not dlg2.go.isEnabled(), "pencere seçilmemişken Yazdır kapalı")
r = []; dlg2.done = lambda code: r.append(code); dlg2.pick.click(); ok(r == [PICK], "Pencere seç düğmesi PICK döndürür")
# komut
ed.printRequested.disconnect(); fired = []; ed.printRequested.connect(lambda: fired.append(1)); say("plot"); ok(fired, "plot komutu yazdırmayı açar")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
