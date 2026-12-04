import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents(); ed = w.editor; ed.scale = 1.0
msgs = []; ed.message.connect(msgs.append)
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def say(*ts):
    for t in ts: w._submitted(t)
say("di", "0,0", "3,4"); ok(any("Mesafe = 5" in m and "Açı" in m for m in msgs), f"mesafe 5: {msgs[-1]}")
say("id", "7,8", ""); ok(any("X = 7" in m and "Y = 8" in m for m in msgs), "koordinat")
say("aa", "0,0", "10,0", "10,5", "0,5", ""); ok(any("Alan = 50" in m and "Çevre = 30" in m for m in msgs), f"alan 50 / çevre 30: {msgs[-1]}")
ed.create("pline", pts=[(0, 0), (4, 0), (4, 3), (0, 3)], close=True); ed.create("circle", c=(20, 0), r=2)
say("aa", "n", "2,0"); ok("Alan = 12" in msgs[-1] and "Çevre = 14" in msgs[-1], f"nesne modu polilin: {msgs[-1]}")
say("22,0"); ok("Alan = 12.5664" in msgs[-1], f"daire: {msgs[-1]}"); ed.end_tool()
ed.set_selection(list(w.cad.msp)); n = len(msgs); say("li"); ok(len(msgs) - n == 2 and "LWPOLYLINE" in msgs[-2] + msgs[-1] and "CIRCLE" in msgs[-2] + msgs[-1], f"liste: {msgs[-2:]}")
ed.clear_selection(); w.view.fit(); app.processEvents(); s0 = w.view.transform().m11()
say("zw", "0,0", "2,2"); s1 = w.view.transform().m11(); ok(s1 > s0 * 2, f"pencere yakınlaştırdı ({s0:.2f} → {s1:.2f})")
say("zp"); ok(abs(w.view.transform().m11() - s0) < 1e-9, "önceki görünüme döndü")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
