"""Başsız duman testi: DWG aç -> çiz -> ekran görüntüsü -> DWG kaydı (doğrulamalı)."""
import os, sys, shutil
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp.document import CadDocument

src, outdir = Path(sys.argv[1]), Path(sys.argv[2])
outdir.mkdir(parents=True, exist_ok=True)
app = QApplication([])
w = MainWindow(); w.resize(1200, 750); w.show()
w.load(CadDocument.open(src))
app.processEvents()
w.grab().save(str(outdir / "ekran.png"))
print("açıldı:", w.cad.name, "| nesne:", len(w.cad.msp), "| katman:", w.layers.topLevelItemCount())
item = w.layers.topLevelItem(2); print("kapatılan katman:", item.text(0))
item.setCheckState(0, __import__("PySide6.QtCore").QtCore.Qt.Unchecked)  # bir katmanı kapat
app.processEvents()
img = w.view.grab().toImage()
red = sum(1 for x in range(0, img.width(), 2) for y in range(0, img.height(), 2) if (c := img.pixelColor(x, y)).red() > 200 and c.green() < 60 and c.blue() < 60)
print("DUVAR kapalıyken kırmızı piksel:", red, "(açıkken yüzlerce olmalı)")
w.grab().save(str(outdir / "ekran_katman_kapali.png"))
tmp, dwg, problems = w.cad.prepare_dwg()
print("DWG:", dwg.name, dwg.stat().st_size, "bayt | sorunlar:", problems)
shutil.rmtree(tmp)
