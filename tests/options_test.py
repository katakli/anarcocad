import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings
from cadapp.main_window import MainWindow
from cadapp.options import OptionsDialog, st
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed, v = w.editor, w.view
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
d = OptionsDialog(w); d.show()
d.cross.setValue(25); d.grip.setValue(6); d.pickbox.setValue(12); d.snapap.setValue(20)
d.bg.setCurrentIndex(3); d.lw.setChecked(False)
d.osnap.setChecked(False); d.ortho.setChecked(True); d.kinds["yakın"].setChecked(True); d.kinds["uç"].setChecked(False)
d.accept(); app.processEvents()
ok(v.cross_pct == 25 and v.grip_px == 6 and v.pick_px == 12 and v.snap_px == 20, "görünüm/seçim değerleri uygulandı")
ok(v.bg == "#ffffff" and not v.lw_display, "arka plan beyaz, kalınlık gösterimi kapalı")
ok(not ed.osnap and ed.ortho and "yakın" in ed.snap_kinds and "uç" not in ed.snap_kinds, "yakalama ayarları editörde")
ok(not w.act_osnap.isChecked() and w.act_ortho.isChecked() and w.snap_acts["yakın"].isChecked() and not w.snap_acts["uç"].isChecked(), "menü işaretleri güncellendi")
ed.create("line", a=(0, 0), b=(10, 0)); w.view.fit(); app.processEvents(); w.view.grab()
ok(w.view.scene().backgroundBrush().color().name() == "#ffffff", "sahne zemini beyaz")
# kalıcılık: yeni pencere
w2 = MainWindow(); w2.show()
ok(w2.view.bg == "#ffffff" and w2.view.grip_px == 6 and w2.view.snap_px == 20 and w2.view.cross_pct == 25, "yeni açılışta ayarlar hatırlandı")
ok(not w2.editor.osnap and w2.editor.ortho and "uç" not in w2.editor.snap_kinds, "yakalama varsayılanları hatırlandı")
# komut
n = []; ed.dialogRequested.disconnect(); ed.dialogRequested.connect(n.append); w._submitted("op"); ok(n == ["options"], "OP komutu")
d = OptionsDialog(w); d.cur.setCurrentIndex(d.cur.findData("#ffeb3b")); d.accept()
ok(v.cursor_color == "#ffeb3b" and v.cursor_qcolor().name() == "#ffeb3b", "imleç rengi sarı")
w3 = MainWindow(); ok(w3.view.cursor_qcolor().name() == "#ffeb3b", "imleç rengi hatırlandı")
d = OptionsDialog(w); d.cur.setCurrentIndex(0); d.accept(); ok(v.cursor_color == "" and v.cursor_qcolor().name() == "#000000", "otomatik: beyaz zeminde siyah imleç")
d = OptionsDialog(w); d.cur.addItem("x", "#123456"); d.cur.setCurrentIndex(d.cur.count() - 1); d.bg.addItem("y", "#223344"); d.bg.setCurrentIndex(d.bg.count() - 1); d.accept()
ok(v.cursor_color == "#123456" and v.bg == "#223344", "özel renkler uygulandı")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
