"""WBLOCK (seçimi dosyaya yaz) ve blok kitaplığı (klasördeki DXF/DWG dosyalarını blok olarak ekle)."""
import re
from pathlib import Path

import ezdxf
from ezdxf.addons.importer import Importer
from ezdxf.math import Matrix44

from . import tools
from .modify import ModifyTool

INVALID = re.compile(r'[<>/\\":;?*|,=`]')


def write_wblock(doc, ents, base, path):
    """Nesneleri (taban noktası orijine gelecek şekilde) yeni bir DXF dosyasına yazar. Yazılan nesne sayısı döner."""
    new = ezdxf.new("R2018", setup=False)
    for k in ("$INSUNITS", "$MEASUREMENT", "$LUNITS", "$LUPREC", "$AUPREC"):
        if k in doc.header:
            try:
                new.header[k] = doc.header[k]
            except Exception:
                pass
    m = Matrix44.translate(-base[0], -base[1], 0)
    copies = []
    for e in ents:
        c = e.copy()
        try:
            c.transform(m)
        except Exception:
            pass
        copies.append(c)
    imp = Importer(doc, new)
    imp.import_entities(copies, new.modelspace())
    imp.finalize()
    new.saveas(str(path))
    return len(copies)


class WblockTool(ModifyTool):
    NAME = "WBLOCK (DOSYAYA BLOK)"

    def stage_prompt(self):
        return "WBLOCK  Taban noktası:"

    def on_point(self, p):
        if self.stage == 1:
            self.ed.pending = ("wblock", list(self.sel), p)
            self.ed.dialogRequested.emit("wblock_dialog")


def wblock_dialog(parent, ed):
    from PySide6.QtWidgets import QFileDialog
    tag = ed.pending
    ed.pending = None
    if not tag or tag[0] != "wblock":
        ed.end_tool()
        return
    _t, sel, base = tag
    path, _ = QFileDialog.getSaveFileName(parent, "Bloğu dosyaya yaz", str(ed.cad.path.parent) if ed.cad.path else "", "DXF (*.dxf)")
    if path:
        if not path.lower().endswith(".dxf"):
            path += ".dxf"
        try:
            n = write_wblock(ed.cad.doc, [e for e in sel if e.is_alive], base, path)
            ed.message.emit(f"{n} nesne yazıldı: {path}")
        except Exception as ex:
            ed.message.emit(f"Yazılamadı: {ex}")
    ed.end_tool()


# ---- kitaplık ----
def scan_library(folder, query=""):
    """Klasörde (alt klasörler dahil) DXF/DWG dosyaları: [Path], ada göre sıralı, query süzgeçli."""
    root = Path(folder)
    if not root.is_dir():
        return []
    q = query.casefold().strip()
    out = [p for p in root.rglob("*") if p.suffix.lower() in (".dxf", ".dwg") and p.is_file() and q in p.stem.casefold()]
    return sorted(out, key=lambda p: str(p).casefold())[:5000]


def block_name_for(doc, path):
    base = INVALID.sub("_", Path(path).stem) or "BLOK"
    return base


def define_block_from_file(doc, path, name=None):
    """Dosyanın model uzayını bloğa dönüştürüp çizime ekler. Aynı adlı blok varsa onu kullanır. Blok adını döndürür."""
    name = name or block_name_for(doc, path)
    if name in doc.blocks:
        return name
    from .document import CadDocument
    src = CadDocument.open(path).doc
    ents = [e for e in src.modelspace() if e.dxftype() != "VIEWPORT"]
    base = src.header.get("$INSBASE", (0, 0, 0))
    blk = doc.blocks.new(name, base_point=tuple(base))
    imp = Importer(src, doc)
    imp.import_entities(ents, blk)
    imp.finalize()
    return name


def library_dialog(parent, ed):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QVBoxLayout)
    st = QSettings("kayin", "cad")
    dlg = QDialog(parent)
    dlg.setWindowTitle("Blok kitaplığı")
    dlg.resize(560, 480)
    lay = QVBoxLayout(dlg)
    top = QHBoxLayout(); lay.addLayout(top)
    folder = QLabel(st.value("blocklib_dir", "") or "(klasör seçilmedi)")
    b_dir = QPushButton("Klasör seç…")
    top.addWidget(folder, 1); top.addWidget(b_dir)
    search = QLineEdit(); search.setPlaceholderText("Ara…")
    lay.addWidget(search)
    lst = QListWidget(); lay.addWidget(lst)
    info = QLabel(""); lay.addWidget(info)
    row = QHBoxLayout(); lay.addLayout(row)
    b_ins, b_close = QPushButton("Ekle"), QPushButton("Kapat")
    row.addStretch(1); row.addWidget(b_ins); row.addWidget(b_close)

    def fill():
        lst.clear()
        d = st.value("blocklib_dir", "") or ""
        files = scan_library(d, search.text()) if d else []
        for p in files:
            rel = str(p.relative_to(d)) if d else p.name
            lst.addItem(rel)
            lst.item(lst.count() - 1).setData(256, str(p))
        info.setText(f"{len(files)} dosya" if d else "Önce kitaplık klasörünü seçin.")

    def pick_dir():
        d = QFileDialog.getExistingDirectory(dlg, "Blok kitaplığı klasörü", st.value("blocklib_dir", "") or "")
        if d:
            st.setValue("blocklib_dir", d)
            folder.setText(d)
            fill()

    def do_insert():
        it = lst.currentItem()
        if not it:
            return
        try:
            name = define_block_from_file(ed.cad.doc, it.data(256))
        except Exception as ex:
            info.setText(f"Okunamadı: {ex}")
            return
        ed.cad.modified = True
        dlg.accept()
        ed.start_tool("insert")
        if ed.tool is not None:
            ed.tool.on_text(name)
    b_dir.clicked.connect(pick_dir); search.textChanged.connect(fill); b_ins.clicked.connect(do_insert)
    b_close.clicked.connect(dlg.reject); lst.itemDoubleClicked.connect(lambda _i: do_insert())
    fill()
    dlg.exec()


tools.TOOLS["wblock"] = WblockTool
