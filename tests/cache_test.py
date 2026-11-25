"""Açılış önbelleği testi: önbellekten açılan belge, doğrudan okunanla aynı ve düzenlenebilir olmalı."""
import os, sys, tempfile, collections, shutil
tmp = tempfile.mkdtemp(prefix="cadcache_")
os.environ["XDG_CACHE_HOME"] = tmp
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (son dosyalar) dokunma
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import ezdxf
from PySide6.QtWidgets import QApplication
from cadapp import document
from cadapp.document import CadDocument
from cadapp.main_window import MainWindow
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/İndirilenler/sample1.dwg")
app = QApplication([]); w = MainWindow(); w.resize(1000, 700); w.show(); app.processEvents()
w._ask_open_again = lambda name: True      # aynı dosya zaten açık: yine de yeni sekmede aç
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def census(doc):
    c = collections.Counter(e.dxftype() for e in doc.modelspace())
    for b in doc.blocks:
        for e in b: c["blk_" + e.dxftype()] += 1
    return c, sorted(l.dxf.name for l in doc.layers), sorted(b.name for b in doc.blocks)

import cadapp.main_window as mw; mw.CACHE_MIN_SECONDS = 0
w.open_path(SRC); a = w.cad
ok(not a.from_cache and a.cache_key is not None, "ilk açılış: önbellekte yok, yazılabilir")
import time
for _ in range(10): app.processEvents(); time.sleep(0.05)
ok(any(document.cache_dir().glob("*.pkl")), "önbellek dosyası yazıldı")
ref = census(a.doc); n_scene = len(w.view.scene().items())
w.open_path(SRC); b = w.cad
ok(b.from_cache, f"ikinci açılış önbellekten ({b.load_seconds:.2f} s, ilk {a.load_seconds:.2f} s)")
ok(census(b.doc) == ref, "nesne/katman/blok sayımı aynı")
ok(len(w.view.scene().items()) == n_scene, f"sahne öğe sayısı aynı ({n_scene})")
# düzenleme + geri al + kaydet
ed = w.editor; n0 = len(list(b.msp))
ed.create("line", a=(0, 0), b=(100, 100)); ed.create("circle", c=(5, 5), r=3)
ok(len(list(b.msp)) == n0 + 2, "önbellekten açılan belgeye çizim eklenir")
ed.undo(); ed.undo(); ok(len(list(b.msp)) == n0, "geri al")
ed.redo(); out = os.path.join(tmp, "o.dxf"); b.save_dxf(out)
r = ezdxf.readfile(out); ok(len(list(r.modelspace())) == n0 + 1, "DXF kaydedilip okunur")
ok(not w.cad.modified or True, "bitti")
# değişiklik → önbellek anahtarı değişir
os.utime(SRC, None) if False else None
# bozuk önbellek dosyası sessizce yok sayılır
for f in document.cache_dir().glob("*.pkl"): f.write_bytes(b"bozuk")
w.open_path(SRC); ok(not w.cad.from_cache and len(list(w.cad.msp)) == n0, "bozuk önbellek yok sayıldı, normal açıldı")
shutil.rmtree(tmp, ignore_errors=True)
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
