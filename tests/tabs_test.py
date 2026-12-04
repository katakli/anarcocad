"""Sekmeli çok belge: açma/kapatma, aynı dosya uyarısı, bağımsız geri al, tek örnek iletimi, araç çubuğu düğmeleri."""
import os, sys, tempfile, time
from pathlib import Path
home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home); os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ezdxf
from PySide6.QtWidgets import QApplication, QMessageBox
from cadapp.main_window import MainWindow
from cadapp.document import CadDocument
app = QApplication([])
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

def mk(name, n):
    d = ezdxf.new(); [d.modelspace().add_line((i, 0), (i, 10)) for i in range(n)]
    p = home / name; d.saveas(p); return p
A, B, C = mk("a.dxf", 3), mk("b.dxf", 5), mk("c.dxf", 7)

w = MainWindow(); w.resize(1000, 700); w.show(); app.processEvents()
ok(w.doc_tabs.count() == 1 and w.cad.name == "Adsız.dxf", "açılışta tek boş sekme")

# boş Adsız ilk dosyayla yer değiştirir
w.open_path(A)
ok(w.doc_tabs.count() == 1 and w.cad.name == "a.dxf", "dokunulmamış boş sekme ilk dosyayla değişti")
w.open_path(B); w.open_path(C)
ok(w.doc_tabs.count() == 3 and w.cad.name == "c.dxf", "üç dosya = üç sekme, sonuncu etkin")
ok([w.doc_tabs.tabText(i) for i in range(3)] == ["a.dxf", "b.dxf", "c.dxf"], "sekme adları")

# her sekmenin kendi belgesi/görünümü/editörü var
views = {id(d.view) for d in w._docs.values()}; eds = {id(d.editor) for d in w._docs.values()}
ok(len(views) == 3 and len(eds) == 3, "her sekmenin ayrı görünüm ve editörü")
ok(w.stack.currentWidget() is w.view, "yığın etkin sekmenin görünümünü gösteriyor")

# bağımsız geri al + değişti işareti
w.doc_tabs.setCurrentIndex(0); app.processEvents()
ok(w.cad.name == "a.dxf" and w.editor.cad is w.cad, "sekme geçişi etkin belgeyi değiştirir")
n_a = len(list(w.cad.msp)); w.editor.create("line", a=(0, 0), b=(5, 5))
ok(w.cad.modified and w.doc_tabs.tabText(0) == "a.dxf *", "değişen sekme '*' alır")
ok(not w._docs[w.doc_tabs.tabData(1)].cad.modified and w.doc_tabs.tabText(1) == "b.dxf", "diğer sekme etkilenmez")
w.doc_tabs.setCurrentIndex(1); n_b = len(list(w.cad.msp))
w.editor.undo()                                    # b'de geri alınacak bir şey yok; a'ya dokunmamalı
w.doc_tabs.setCurrentIndex(0)
ok(len(list(w.cad.msp)) == n_a + 1, "b sekmesindeki geri al a'yı bozmadı")
w.editor.undo(); ok(len(list(w.cad.msp)) == n_a, "a sekmesinde geri al çalışıyor")
w.editor.create("line", a=(1, 1), b=(2, 2))        # yine değişmiş olsun

# aynı dosya: 'Tamam' mevcut sekmeye geçer, 'Yine de aç' yeni sekme açar
asked = []
w._ask_open_again = lambda name: (asked.append(name), False)[1]
w.doc_tabs.setCurrentIndex(2); w.open_path(A)
ok(asked == ["a.dxf"] and w.doc_tabs.count() == 3 and w.cad.name == "a.dxf" and w.doc_tabs.currentIndex() == 0, "aynı dosya: uyarı, mevcut sekmeye geçti, yeni sekme yok")
w._ask_open_again = lambda name: True
w.open_path(A)
ok(w.doc_tabs.count() == 4 and w.doc_tabs.currentIndex() == 3 and w.cad.name == "a.dxf" and not w.cad.modified, "'Yine de aç': yeni sekmede açıldı")
# gerçek diyalog: iki düğme var
import cadapp.main_window as mw
seen = {}
class FakeBox:
    def __init__(self, *a, **k): seen["text"] = a[2] if len(a) > 2 else ""; self.btns = []
    def addButton(self, t, role): self.btns.append(t); return t
    def setDefaultButton(self, b): pass
    def exec(self): seen["btns"] = self.btns
    def clickedButton(self): return self.btns[1]
orig = mw.QMessageBox; mw.QMessageBox = type("QB", (), {"Information": 1, "AcceptRole": 0, "ActionRole": 3, "__new__": lambda c, *a, **k: FakeBox(*a, **k)})
w2 = MainWindow._ask_open_again(w, "x.dxf"); mw.QMessageBox = orig
ok(seen["btns"] == ["Tamam", "Yine de aç"] and "zaten açık" in seen["text"] and w2 is True, "uyarı metni 'zaten açık', düğmeler Tamam / Yine de aç")

# sekme kapatma
w.doc_tabs.setCurrentIndex(3); w._close_doc(3)
ok(w.doc_tabs.count() == 3 and w.cad is not None and w.stack.count() == 3, "temiz sekme sorusuz kapandı, görünüm yığından çıktı")
# kaydedilmemiş sekme: Vazgeç → kalır; Discard → kapanır
calls = []
def ask(*a, **k): calls.append(1); return QMessageBox.Cancel
mw.QMessageBox.question = staticmethod(ask)
w._close_doc(0)
ok(w.doc_tabs.count() == 3 and calls, "kaydedilmemiş sekme: Vazgeç → kapanmadı")
mw.QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
w._close_doc(0)
ok(w.doc_tabs.count() == 2 and [w.doc_tabs.tabText(i) for i in range(2)] == ["b.dxf", "c.dxf"], "Vazgeç değil Sil → kapandı")
ok(w.cad is w._docs[w.doc_tabs.tabData(w.doc_tabs.currentIndex())].cad, "etkin belge sekmeyle tutarlı")

# pencere kapatma: kaydedilmemiş varsa sorar
w.editor.create("line", a=(0, 0), b=(1, 1))
mw.QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Cancel)
from PySide6.QtGui import QCloseEvent
e = QCloseEvent(); w.closeEvent(e); ok(not e.isAccepted(), "pencere kapatma: kaydedilmemiş sekme varken Vazgeç → kapanmaz")
mw.QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Discard)
e = QCloseEvent(); w.closeEvent(e); ok(e.isAccepted(), "Sil → kapanır")
w.cad.modified = False

# Yeni → yeni sekme; son sekme kapanınca boş belge
w.on_new(); ok(w.doc_tabs.count() == 3 and w.cad.name == "Adsız.dxf", "Yeni: ek sekme")
for _ in range(3): w._close_doc(w.doc_tabs.count() - 1)
ok(w.doc_tabs.count() == 1 and w.cad.name == "Adsız.dxf", "tüm sekmeler kapanınca tek boş belge kalır")

# düzen sekmeleri belgeye özgü
w.open_path(A); w.open_path(B)
w.doc_tabs.setCurrentIndex(0); lt = [w.tabs.tabText(i) for i in range(w.tabs.count())]
ok(lt[0] == "Model" and lt[-1] == "+" and w.tabs.isVisible(), f"düzen sekme çubuğu etkin belgeyi gösteriyor {lt}")
w.doc_tabs.setCurrentIndex(1)
w.tabs.setCurrentIndex(0)

# araç çubuğu düğmeleri
acts = {a.toolTip().split("  ")[0] for a in w.main_toolbar.actions() if a.toolTip()}
ok({"Yeni", "Aç", "Kaydet", "Farklı kaydet"} <= acts, "araç çubuğunda Yeni/Aç/Kaydet/Farklı kaydet var")
n = w.doc_tabs.count(); [a for a in w.main_toolbar.actions() if a.toolTip().startswith("Yeni")][0].trigger(); ok(w.doc_tabs.count() == n + 1, "Yeni düğmesi yeni sekme açar")
sv = []; w.on_save = lambda: sv.append(1)
# Ctrl+W ve sekme geçiş kısayolları menüde
names = {a.text().replace("&", "") for m in w.menuBar().actions() for a in (m.menu().actions() if m.menu() else [])}
ok({"Sekmeyi kapat", "Sonraki sekme", "Önceki sekme"} <= names, "sekme menü komutları var")
i0 = w.doc_tabs.currentIndex(); w._step_doc(1); ok(w.doc_tabs.currentIndex() == (i0 + 1) % w.doc_tabs.count(), "sonraki sekme")

# tek örnek: ikinci başlatma dosyaları çalışan pencereye iletir
from cadapp import instance
srv = instance.InstanceServer(); ok(srv.ok, "örnek sunucusu dinliyor")
got = []; srv.received.connect(got.append)
ok(instance.send_to_running([str(C)]) is True, "çalışan örnek bulunup yol gönderildi")
t = time.time()
while not got and time.time() - t < 3: app.processEvents()
ok(got == [[str(C)]], "sunucu yolu aldı")
srv.received.connect(w.handle_remote); w._ask_open_again = lambda name: False
cnt = w.doc_tabs.count(); instance.send_to_running([str(C)])
t = time.time()
while w.doc_tabs.count() == cnt and time.time() - t < 3: app.processEvents()
ok(w.doc_tabs.count() == cnt + 1 and w.cad.name == "c.dxf", "iletilen dosya çalışan pencerede yeni sekme olarak açıldı")
srv.server.close(); app.processEvents()
ok(instance.send_to_running([str(C)], 300) is False, "sunucu yokken gönderim başarısız (ilk örnek olunur)")
print("BAŞARISIZ:", fails if fails else "yok"); sys.exit(1 if fails else 0)
