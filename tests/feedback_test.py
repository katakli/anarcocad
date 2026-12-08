"""Geri bildirim: köşe düğmesi, rapor içeriği, mailto adresi, klasöre kayıt, hata kaydı."""
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
os.environ["HOME"] = tempfile.mkdtemp(prefix="cadhome_")          # Belgeler klasörü ve hata.log geçici yere
from urllib.parse import unquote
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import feedback

app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

btn = w.feedback_btn
ok(btn.isVisible() and btn.parent() is w.statusBar() or btn.isVisible() and w.statusBar().isAncestorOf(btn), "durum çubuğunda Geri bildirim düğmesi görünüyor")
w.menuBar().setNativeMenuBar(True); app.processEvents()
ok(btn.isVisible(), "global menüde (yerel menü çubuğu) de görünür")

# hata kaydı
feedback.install_excepthook()
sys_hook_out = []
try:
    raise ValueError("deneme hatası")
except ValueError:
    old = sys.stderr; sys.stderr = open(os.devnull, "w")
    sys.excepthook(*sys.exc_info()); sys.stderr = old
ok(any("deneme hatası" in e for e in feedback.recent_errors()), "hata bellekte")
ok(feedback.log_path().exists() and "deneme hatası" in feedback.log_path().read_text(encoding="utf-8"), "hata.log yazıldı")

w.cmd.log("Komut: LINE")
d = feedback.FeedbackDialog(w)
urls, msgs = [], []
d.open_url = lambda u: (urls.append(u.toString()), True)[1]
d.inform = lambda *a: msgs.append(a[-1])
d.send()
ok(urls == [] and msgs and "yazın" in msgs[0], "boş rapor gönderilmez")

d.title.setText("Tarama seçilemiyor"); d.text.setPlainText("Desene tıklıyorum, seçmiyor.")
d.kind.buttons()[1].setChecked(True)
r = d.report()
ok("Eksik özellik" in r and "Tarama seçilemiyor" in r and "AnarcoCAD" in r, "rapor tür, başlık ve sürüm içeriyor")
ok("Komut: LINE" in r and "deneme hatası" in r, "son komutlar ve hata kaydı eklendi")
ok(".dxf" not in r.lower() and ".dwg" not in r.lower(), "dosya adı yok")
d.c_cmd.setChecked(False); d.c_sys.setChecked(False)
r2 = d.report()
ok("Komut: LINE" not in r2 and "Python" not in r2, "işaretler kaldırılınca eklenmiyor")
d.c_cmd.setChecked(True); d.c_sys.setChecked(True)

d.send()
mail = [u for u in urls if u.startswith("mailto:")]
ok(len(mail) == 1 and mail[0].startswith("mailto:bfkengineering2026@gmail.com?"), "mailto doğru adrese")
ok("Tarama seçilemiyor" in unquote(mail[0]), "konu ve gövde mailto içinde")
ok(d.saved_dir and (d.saved_dir / "rapor.txt").exists() and (d.saved_dir / "ekran.png").exists(), f"klasöre rapor + ekran görüntüsü: {d.saved_dir}")
ok(any(u.startswith("file:") for u in urls), "ekran görüntüsü klasörü açıldı")

long = feedback.mailto_url("k", "x" * 5000)
ok(len(unquote(long)) < 2100 and "kısaltıldı" in unquote(long), "uzun gövde kısaltılıyor")

# e-posta programı yoksa panoya kopyalar
d2 = feedback.FeedbackDialog(w); d2.text.setPlainText("abc")
d2.open_url = lambda u: False; m2 = []; d2.inform = lambda *a: m2.append(a[-1])
d2.send()
ok(m2 and "panoya" in m2[-1] and "abc" in app.clipboard().text(), "e-posta açılamazsa panoya kopyalandı")

if len(sys.argv) > 1:                          # ekran görüntüsü
    w.grab().save(sys.argv[1] + "_win.png"); d3 = feedback.FeedbackDialog(w); d3.show(); app.processEvents(); d3.grab().save(sys.argv[1] + "_dlg.png")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
