"""Durum çubuğu YAKALAMA/ORTHO düğmeleri: tık, F3/F8, OS komutu, menüden tür, sekme/editör değişiminde eşitlik."""
import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
sb, ob = w.snap_btn, w.ortho_btn
ok(sb.isVisible() and ob.isVisible() and sb.text() == "YAKALAMA" and ob.text() == "ORTHO", "düğmeler durum çubuğunda")
ok(sb.isChecked() == ed.osnap and ob.isChecked() == ed.ortho, "başlangıç durumu eşit")
s0 = ed.osnap
sb.click(); app.processEvents()
ok(ed.osnap == (not s0) and sb.isChecked() == ed.osnap and w.act_osnap.isChecked() == ed.osnap, "düğmeye tık: yakalama değişti, menü de")
sb.click(); app.processEvents(); ok(ed.osnap == s0, "ikinci tık geri aldı")
def key(k):
    w.view.keyPressEvent(QKeyEvent(QEvent.KeyPress, k, Qt.NoModifier)); app.processEvents()
key(Qt.Key_F3); ok(ed.osnap == (not s0) and sb.isChecked() == ed.osnap and w.act_osnap.isChecked() == ed.osnap, "F3 → düğme ve menü eşit")
key(Qt.Key_F3)
key(Qt.Key_F8); ok(ed.ortho and ob.isChecked() and w.act_ortho.isChecked(), "F8 → ORTHO düğmesi")
key(Qt.Key_F8); ok(not ed.ortho and not ob.isChecked(), "F8 kapattı")
w._submitted("os"); ok(ed.osnap == (not s0) and sb.isChecked() == ed.osnap, "OS komutu → düğme")
w._submitted("os")
ob.click(); ok(ed.ortho and w.act_ortho.isChecked(), "ORTHO düğmesi")
ob.click()
m = sb.menu()
acts = {a.text().split("  ")[0]: a for a in m.actions() if a.text()}
ok("Uç noktası" in acts and "Yakalama ayarları…" in acts and "Hepsini seç" in acts, f"menüde türler ve ayarlar var ({len(acts)} öğe)")
a = acts["Çeyrek nokta"]; was = "çeyrek" in ed.snap_kinds
a.trigger(); ok(("çeyrek" in ed.snap_kinds) != was and w.snap_acts["çeyrek"].isChecked() == ("çeyrek" in ed.snap_kinds), "menüden tür aç/kapat")
acts["Hiçbirini seçme"].trigger(); ok(not ed.snap_kinds, "hiçbiri")
acts["Hepsini seç"].trigger(); ok(len(ed.snap_kinds) == 12, "hepsi")
one = [x for x in m.actions() if x.menu()][0].menu()
ed.start_tool("line"); [x for x in one.actions() if x.text().startswith("Merkez")][0].trigger()
ok(ed.snap_override == {"merkez"}, "tek seferlik merkez")
ed.end_tool()
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
