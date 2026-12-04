"""Geri al/yinele: birden çok işlemi art arda geri alma/yineleme (aynı nesne üzerinde)."""
import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.show()
ed, msp = w.editor, w.cad.msp
say = lambda *ts: [w._submitted(t) for t in ts]
def snap(): return sorted((e.dxftype(), tuple(round(v, 3) for v in (e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y))) if e.dxftype()=="LINE" else (e.dxftype(),) for e in msp)
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

ed.create("line", a=(0,0), b=(100,0)); s0 = snap()
ed.set_selection(list(msp)); say("m", "0,0", "10,0"); s1 = snap()
ed.set_selection(list(msp)); say("ro", "0,0", "90"); s2 = snap()
ed.set_selection(list(msp)); say("sc", "0,0", "2"); s3 = snap()
ed.set_selection(list(msp)); say("co", "0,0", "0,50", ""); s4 = snap()
ok(len(msp) == 2, f"4 işlem sonrası 2 nesne ({len(msp)})")
for want, name in ((s3, "kopyala"), (s2, "ölçekle"), (s1, "döndür"), (s0, "taşı")):
    ed.undo(); ok(snap() == want, f"{name} geri alındı")
ok(len(msp) == 0, "ilk (oluşturma) işlemi de geri alındı" ) if False else None
ed.undo(); ok(len(msp) == 0, f"oluşturma geri alındı → {len(msp)} nesne")
for want, name in ((s0, "oluşturma"), (s1, "taşı"), (s2, "döndür"), (s3, "ölçekle"), (s4, "kopyala")):
    ed.redo(); ok(snap() == want, f"{name} yinelendi")
# karışık: geri al, yeni işlem (yinele yığını silinir), tekrar geri al
ed.undo(); ed.undo(); ed.set_selection(list(msp)); say("m", "0,0", "5,5")
for _ in range(6): ed.undo()
ok(len(msp) == 0, f"hepsi geri alındı → {len(msp)}")
for _ in range(6): ed.redo()
print("son durum nesne:", len(msp))
# silme + geri al + başka işlem
ed.set_selection(list(msp)); ed.erase(list(ed.selection)); ed.undo(); ed.set_selection(list(msp)); say("m", "0,0", "1,1")
for _ in range(20): ed.undo()
ok(len(msp) == 0, "uzun geri alma zinciri çökmeden bitti")
print("\nBAŞARISIZ:", fails)
