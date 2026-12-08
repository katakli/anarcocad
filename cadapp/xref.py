"""Dış referans (XREF): bağla, yeniden yükle, ayır, bloğa dönüştür (bind).

Dış çizimin model uzayı, xref bloğunun içine yalnız GÖSTERİM için yüklenir (katmanlar “ad|katman” adıyla gelir,
bağımlı katman bayrağı 16). Kayıtta xref bloğunun içeriği silinir; dosyada yalnız yol kalır (AutoCAD'deki gibi),
kayıttan sonra gösterim içeriği geri konur."""
import contextlib
from pathlib import Path

from ezdxf.addons.importer import Importer

from . import tools
from .tools import Tool

BLK_XREF, BLK_OVERLAY, BLK_DEPENDENT = 4, 8, 16
SEP = "|"


def xref_blocks(doc):
    return [b for b in doc.blocks if b.block is not None and b.block.is_xref]


def resolve_path(cad, raw):
    """xref yolunu bulur: mutlak, ya da çizim klasörüne göre; bulunamazsa None."""
    p = Path(str(raw))
    cands = [p] if p.is_absolute() else []
    if cad.path:
        cands.append(cad.path.parent / p)
        cands.append(cad.path.parent / p.name)
    cands.append(p)
    return next((c for c in cands if c.exists()), None)


def _mark_dependent_layer(doc, name, src_layer=None):
    if name not in doc.layers:
        ly = doc.layers.add(name)
        if src_layer is not None:
            try:
                ly.color = src_layer.color
                ly.dxf.linetype = src_layer.dxf.get("linetype", "Continuous") if src_layer.dxf.get("linetype", "Continuous") in doc.linetypes else "Continuous"
                ly.dxf.lineweight = src_layer.dxf.get("lineweight", -3)
                if not src_layer.is_on():
                    ly.off()
            except Exception:
                pass
    ly = doc.layers.get(name)
    ly.dxf.flags = ly.dxf.get("flags", 0) | BLK_DEPENDENT
    return ly


def clear_content(doc, blk):
    for e in list(blk):
        blk.delete_entity(e)


def load_content(cad, blk):
    """xref bloğunun gösterim içeriğini dış çizimden yükler. (yüklendi mi, ileti)."""
    name = blk.name
    raw = blk.block.dxf.xref_path
    path = resolve_path(cad, raw)
    clear_content(cad.doc, blk)
    if path is None:
        return False, f"XREF “{name}”: dosya bulunamadı ({raw})"
    try:
        from .document import CadDocument
        src = CadDocument.open(path).doc
    except Exception as ex:
        return False, f"XREF “{name}”: {path.name} okunamadı ({ex})"
    doc = cad.doc
    ents = [e for e in src.modelspace() if e.dxftype() not in ("VIEWPORT",)]
    imp = Importer(src, doc)
    try:
        imp.import_entities(ents, blk)
        imp.finalize()
    except Exception as ex:
        return False, f"XREF “{name}”: içe aktarılamadı ({ex})"
    for e in blk:                                           # üst düzey nesnelerin katmanı “ad|katman”
        old = e.dxf.get("layer", "0")
        new = f"{name}{SEP}{old}"
        sl = src.layers.get(old) if old in src.layers else None
        _mark_dependent_layer(doc, new, sl)
        e.dxf.layer = new
    return True, f"XREF “{name}”: {path.name} yüklendi ({len(ents)} nesne)"


def resolve_all(cad):
    """Belge açılışında tüm xref'lerin içeriğini yükler; iletiler listesi."""
    out = []
    for blk in xref_blocks(cad.doc):
        if not len(list(blk)):
            ok, msg = load_content(cad, blk)
            out.append(msg)
    return out


@contextlib.contextmanager
def stripped(doc):
    """Kayıt sırasında xref bloklarının gösterim içeriğini geçici çıkarır (dosyada yalnız yol kalır)."""
    saved = []
    for blk in xref_blocks(doc):
        ents = list(blk)
        saved.append((blk, ents))
        for e in ents:
            blk.unlink_entity(e)
    try:
        yield
    finally:
        for blk, ents in saved:
            for e in ents:
                blk.add_entity(e)


def unique_name(doc, stem):
    base = "".join(c if c.isalnum() or c in "_-" else "_" for c in stem) or "XREF"
    name, i = base, 1
    while name in doc.blocks:
        i += 1
        name = f"{base}_{i}"
    return name


def attach(ed, path, insert=(0.0, 0.0), scale=1.0, rotation=0.0, overlay=False, relative=True):
    """Dış çizimi bağlar. (blok adı, ileti) döndürür."""
    cad, doc = ed.cad, ed.cad.doc
    p = Path(path)
    stored = str(p)
    if relative and cad.path:
        try:
            stored = str(p.resolve().relative_to(cad.path.parent.resolve()))
        except ValueError:
            stored = str(p.resolve())
    # aynı dosya zaten bağlıysa o bloğu yeniden kullan
    name = next((b.name for b in xref_blocks(doc) if Path(str(b.block.dxf.xref_path)).name == p.name and resolve_path(cad, b.block.dxf.xref_path) == resolve_path(cad, stored)), None)
    if name is None:
        name = unique_name(doc, p.stem)
        doc.add_xref_def(stored, name, flags=BLK_XREF | BLK_DEPENDENT | (BLK_OVERLAY if overlay else 0))
        ok, msg = load_content(cad, doc.blocks.get(name))
    else:
        ok, msg = True, f"XREF “{name}” zaten bağlı; yeni bir yerleştirme eklendi."

    def build(sp, at):
        return [sp.add_blockref(name, (insert[0], insert[1]), dxfattribs={**at, "xscale": scale, "yscale": scale, "zscale": scale, "rotation": rotation})]
    ed.add_entities(build)
    cad.modified = True
    return name, msg


def detach(ed, name):
    """Xref tanımını ve yerleştirmelerini siler (geri alınamaz; yerleştirmeler silinir)."""
    doc = ed.cad.doc
    ins = [e for e in ed.space if e.dxftype() == "INSERT" and e.dxf.name == name]
    if ins:
        ed.erase(ins)
    for layout in doc.layouts:
        for e in list(layout):
            if e.dxftype() == "INSERT" and e.dxf.name == name:
                layout.delete_entity(e)
    prefix = name + SEP
    for ly in [l.dxf.name for l in doc.layers if l.dxf.name.startswith(prefix)]:
        try:
            doc.layers.remove(ly)
        except Exception:
            pass
    doc.blocks.delete_block(name, safe=False)
    ed.cad.modified = True


def bind(ed, name):
    """Xref'i çizime kalıcı blok olarak katar: bağımlı katmanlar “ad$0$katman” olur, blok sıradan bloğa dönüşür."""
    doc = ed.cad.doc
    blk = doc.blocks.get(name)
    if not len(list(blk)):
        ok, msg = load_content(ed.cad, blk)
        if not ok:
            return False, msg
    prefix = name + SEP
    for ly in [l for l in doc.layers if l.dxf.name.startswith(prefix)]:
        new = f"{name}$0${ly.dxf.name[len(prefix):]}"
        for e in blk:
            if e.dxf.get("layer") == ly.dxf.name:
                e.dxf.layer = new
        if new not in doc.layers:
            doc.layers.add(new)
            doc.layers.get(new).color = ly.color
        nl = doc.layers.get(new)
        nl.dxf.flags = nl.dxf.get("flags", 0) & ~BLK_DEPENDENT
        doc.layers.remove(ly.dxf.name)
    blk.block.dxf.flags = blk.block.dxf.get("flags", 0) & ~(BLK_XREF | BLK_OVERLAY | BLK_DEPENDENT)
    blk.block.dxf.xref_path = ""
    ed.cad.modified = True
    return True, f"XREF “{name}” çizime blok olarak katıldı."


def reload(ed, name):
    ok, msg = load_content(ed.cad, ed.cad.doc.blocks.get(name))
    return ok, msg


# ---- araç ve pencere ----
class XattachTool(Tool):
    """XATTACH: dosya seç, yerleştirme noktasını tıkla (Enter: 0,0)."""
    NAME = "DIŞ REFERANS"

    def __init__(self, ed):
        super().__init__(ed)
        self.path = None

    def begin(self):
        self.ed.dialogRequested.emit("xattach_dialog")

    def prompt(self):
        return "XATTACH  Yerleştirme noktası (Enter: 0,0):" if self.path else "XATTACH  Dosya seçiliyor…"

    def on_point(self, p):
        if self.path:
            self._go(p)

    def on_enter(self):
        if self.path:
            self._go((0.0, 0.0))
        else:
            self.ed.end_tool()

    def _go(self, p):
        name, msg = attach(self.ed, self.path, p, overlay=getattr(self.ed, "xref_overlay", False))
        self.ed.message.emit(msg)
        self.ed.layersChanged.emit()
        self.ed.end_tool()


def attach_dialog(parent, ed):
    """Dosya seçtirir; aracın yolunu ayarlar. Seçilmezse araç biter."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    path, _ = QFileDialog.getOpenFileName(parent, "Dış referans olarak bağla", str(ed.cad.path.parent) if ed.cad.path else "", "Çizimler (*.dxf *.dwg)")
    if not path:
        ed.end_tool()
        return
    if ed.cad.path and Path(path).resolve() == ed.cad.path.resolve():
        QMessageBox.information(parent, "XREF", "Çizim kendine referans olamaz.")
        ed.end_tool()
        return
    if ed.tool is not None and isinstance(ed.tool, XattachTool):
        ed.tool.path = path
        ed.toolChanged.emit()


def manager_dialog(parent, ed):
    from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)
    cad, doc = ed.cad, ed.cad.doc
    dlg = QDialog(parent)
    dlg.setWindowTitle("Dış referanslar (XREF)")
    dlg.resize(720, 360)
    lay = QVBoxLayout(dlg)
    tab = QTableWidget(0, 4)
    tab.setHorizontalHeaderLabels(["Ad", "Durum", "Tür", "Kayıtlı yol"])
    tab.setSelectionBehavior(QTableWidget.SelectRows)
    tab.setEditTriggers(QTableWidget.NoEditTriggers)
    tab.horizontalHeader().setStretchLastSection(True)
    lay.addWidget(tab)
    info = QLabel("")
    lay.addWidget(info)

    def fill():
        blks = xref_blocks(doc)
        tab.setRowCount(len(blks))
        for i, b in enumerate(blks):
            raw = b.block.dxf.xref_path
            found = resolve_path(cad, raw)
            st = "Yüklü" if found and len(list(b)) else ("Dosya yok" if not found else "Yüklenmedi")
            for j, v in enumerate((b.name, st, "Bindirme" if b.block.is_xref_overlay else "Ek", str(raw))):
                tab.setItem(i, j, QTableWidgetItem(v))
        info.setText("" if blks else "Bu çizimde dış referans yok.")
    fill()

    def cur():
        r = tab.currentRow()
        return tab.item(r, 0).text() if r >= 0 else None
    row = QHBoxLayout(); lay.addLayout(row)
    btns = {k: QPushButton(k) for k in ("Bağla…", "Yeniden yükle", "Katı (bind)", "Ayır", "Kapat")}
    for b in btns.values():
        row.addWidget(b)

    def do_attach():
        dlg.accept()
        ed.start_tool("xattach")
    def do_reload():
        n = cur()
        if n:
            ok, msg = reload(ed, n)
            ed.message.emit(msg); ed.layersChanged.emit(); fill()
    def do_bind():
        n = cur()
        if n and QMessageBox.question(dlg, "XREF", f"“{n}” çizime kalıcı blok olarak katılsın mı? (Dosyaya bağlantı kopar.)") == QMessageBox.Yes:
            ok, msg = bind(ed, n)
            ed.message.emit(msg); ed.layersChanged.emit(); fill()
    def do_detach():
        n = cur()
        if n and QMessageBox.question(dlg, "XREF", f"“{n}” ayrılsın mı? Yerleştirmeler silinir.") == QMessageBox.Yes:
            detach(ed, n)
            ed.message.emit(f"XREF “{n}” ayrıldı."); ed.layersChanged.emit(); fill()
    btns["Bağla…"].clicked.connect(do_attach); btns["Yeniden yükle"].clicked.connect(do_reload)
    btns["Katı (bind)"].clicked.connect(do_bind); btns["Ayır"].clicked.connect(do_detach); btns["Kapat"].clicked.connect(dlg.reject)
    dlg.exec()


tools.TOOLS["xattach"] = XattachTool
