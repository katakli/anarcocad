import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from pathlib import Path
from PySide6.QtWidgets import QApplication
from cadapp import aliasconfig as A
A.PATH = Path(tempfile.mkdtemp()) / "aliases.json"
from cadapp.main_window import MainWindow
from cadapp.editor import ALIASES
app = QApplication([]); w = MainWindow(); w.show(); ed = w.editor
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
d = A.AliasDialog(w); i = d.cmds.index("line")
d.edits[i].setText("L, LINE, CIZGI, LL"); d.accept()
ok(ALIASES.get("LL") == "line", "yeni kısayol LL eklendi")
w._submitted("ll"); ok(type(ed.tool).__name__ == "LineTool", "LL komutu çizgi aracını başlattı"); ed.end_tool()
d = A.AliasDialog(w); d.edits[d.cmds.index("circle")].setText("C, LL"); ok(isinstance(d.collect(), str), "çakışma reddedildi")
d.edits[d.cmds.index("circle")].setText("C, bad key"); ok(isinstance(d.collect(), str), "geçersiz karakter reddedildi")
d.edits[d.cmds.index("circle")].setText(""); ok(isinstance(d.collect(), str), "boş kısayol reddedildi")
d.edits[d.cmds.index("circle")].setText("C, CIRCLE, DAIRE"); d.edits[d.cmds.index("move")].setText("MM"); d.accept(); ok("M" not in ALIASES and ALIASES.get("MM") == "move", "M kaldırıldı, MM geldi")
ok(A.PATH.exists() and "move" in A.PATH.read_text(), "dosyaya yazıldı")
ALIASES.clear(); ALIASES.update(A.DEFAULTS); A.load(); ok(ALIASES.get("MM") == "move" and ALIASES.get("LL") == "line", "yeniden yüklemede kısayollar geri geldi")
d = A.AliasDialog(w); d._reset(); d.accept(); ok(ALIASES.get("M") == "move" and "MM" not in ALIASES and not A.PATH.exists(), "varsayılana dönüş, dosya silindi")
print("BAŞARISIZ", fails); sys.exit(1 if fails else 0)
