"""Blok nitelikleri: ATTDEF (nitelik tanımı) aracı, ekleme/düzenleme pencereleri, PARÇALA'da niteliklerin yazıya çevrilmesi."""
import math

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout)
from ezdxf.entities import Text

from . import texttool, tools
from .tools import Tool

CONSTANT = 2          # ATTDEF bayrağı: sabit nitelik (sorulmaz)
INVISIBLE = 1


def attdefs_of(doc, block_name):
    """Bloğun sorulacak (sabit olmayan) nitelik tanımları."""
    try:
        blk = doc.blocks.get(block_name)
    except Exception:
        return []
    return [e for e in blk if e.dxftype() == "ATTDEF" and not (e.dxf.get("flags", 0) & CONSTANT)]


def attrib_to_text(a):
    """ATTRIB → aynı görünümde TEXT (parçalamada nitelikler yazıya dönüşür)."""
    attrs = {k: v for k, v in a.dxf.all_existing_dxf_attribs().items() if k in Text.DXFATTRIBS and k not in ("handle", "owner")}
    attrs["text"] = a.dxf.text
    return Text.new(dxfattribs=attrs, doc=a.doc)


class AttdefTool(Tool):
    """Nitelik tanımı: etiket → istem → varsayılan değer → nokta → yükseklik."""
    NAME = "NİTELİK TANIMI"

    def __init__(self, ed):
        super().__init__(ed)
        self.stage = 0          # 0 etiket, 1 istem, 2 varsayılan, 3 nokta, 4 yükseklik
        self.tag = self.prompt_text = self.default = ""
        self.h = ed.text.height

    @property
    def text_input(self):
        return self.stage in (0, 1, 2)

    def begin(self):
        texttool.ensure_style(self.ed.cad.doc, self.ed.text.style)

    def last(self):
        return self.pts[0] if self.pts else None

    def prompt(self):
        return {0: "NİTELİK  Etiket (boşluksuz, örn. ODA_NO):",
                1: f"NİTELİK  İstem (blok eklenirken sorulacak metin) <{self.tag}>:",
                2: "NİTELİK  Varsayılan değer (Enter: boş):",
                3: "NİTELİK  Yazının yerleşim noktası:",
                4: f"NİTELİK  Yazı yüksekliği <{self.h:g}> (sayı yaz ya da tıkla, Enter: bu değer):"}[self.stage]

    def on_text(self, text):
        t = text.strip()
        if self.stage == 0:
            if not t or " " in t:
                self.ed.message.emit("Etiket boş olamaz ve boşluk içeremez.")
                return
            self.tag, self.stage = t.upper(), 1
        elif self.stage == 1:
            self.prompt_text, self.stage = t or self.tag, 2
        elif self.stage == 2:
            self.default, self.stage = t, 3
        else:
            super().on_text(text)
            return
        self.ed.toolChanged.emit()

    def on_enter(self):
        if self.stage == 0:
            self.ed.end_tool()
        elif self.stage == 1:
            self.prompt_text, self.stage = self.tag, 2
            self.ed.toolChanged.emit()
        elif self.stage == 2:
            self.stage = 3
            self.ed.toolChanged.emit()
        elif self.stage == 4:
            self._create(self.h)
        else:
            self.ed.end_tool()

    def on_point(self, p):
        if self.stage == 3:
            self.pts = [p]
            self.stage = 4
            self.ed.toolChanged.emit()
        elif self.stage == 4:
            d = math.dist(self.pts[0], p)
            if d > 1e-9:
                self._create(d)

    def on_number(self, v):
        if self.stage == 4 and v > 0:
            self._create(v)
            return True
        return False

    def _create(self, h):
        ed = self.ed
        ed.text.height = self.h = h
        ed.create("attdef", tag=self.tag, prompt=self.prompt_text, default=self.default, p=self.pts[0], h=h, style=ed.text.style)
        ed.message.emit(f"“{self.tag}” nitelik tanımı eklendi. Blok oluştururken seçime dahil edin.")
        self.stage, self.pts = 0, []
        self.tag = self.prompt_text = self.default = ""
        ed.toolChanged.emit()

    def preview(self, cur):
        if self.stage == 4 and self.pts:
            return [[self.pts[0], cur]]
        return []


tools.TOOLS["attdef"] = AttdefTool


class AttribDialog(QDialog):
    """Blok eklerken nitelik değerlerini sorar / eklenmiş bloğun niteliklerini düzenler.
    items: [(etiket, istem, değer)] ; values() → {etiket: değer}."""

    def __init__(self, parent, title, items):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(420, 80 + 36 * len(items))
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.edits = {}
        for tag, prompt, value in items:
            e = QLineEdit(value)
            self.edits[tag] = e
            form.addRow(prompt or tag, e)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        if self.edits:
            next(iter(self.edits.values())).setFocus()

    def values(self):
        return {tag: e.text() for tag, e in self.edits.items()}


class AttdefDialog(QDialog):
    """Mevcut bir nitelik tanımını (etiket, istem, varsayılan, yükseklik) düzenler."""

    def __init__(self, parent, e):
        super().__init__(parent)
        self.setWindowTitle("Nitelik tanımı")
        d = e.dxf
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.tag, self.prompt, self.default = QLineEdit(d.tag), QLineEdit(d.get("prompt", "")), QLineEdit(d.get("text", ""))
        self.height = QDoubleSpinBox(); self.height.setDecimals(4); self.height.setRange(0.0001, 1e9); self.height.setValue(d.get("height", 1.0))
        form.addRow("Etiket", self.tag)
        form.addRow("İstem", self.prompt)
        form.addRow("Varsayılan değer", self.default)
        form.addRow("Yazı yüksekliği", self.height)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        t = self.tag.text().strip()
        if t and " " not in t:
            self.accept()


class AttsyncTool(Tool):
    """ATTSYNC: seçilen bloğun tüm eklemelerinde nitelikleri blok tanımıyla eşitler (yeni nitelik eklenir, silinen kalkar,
    aynı etiketli niteliklerin değeri korunur)."""
    NAME = "ATTSYNC"

    def begin(self):
        names = sorted({e.dxf.name for e in self.ed.selection if e.is_alive and e.dxftype() == "INSERT"})
        if names:                                   # önceden seçili ekleme varsa doğrudan eşitlenir
            for n in names:
                self.sync(n)

    def prompt(self):
        return "ATTSYNC  Eşitlenecek bloğun bir ekleme nesnesini seçin (Enter: bitir):"

    def on_point(self, p):
        e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
        if e is None or e.dxftype() != "INSERT":
            self.ed.message.emit("Bir blok ekleme nesnesi seçin.")
            return
        self.sync(e.dxf.name)

    def sync(self, name):
        ed = self.ed
        doc = ed.cad.doc
        try:
            blk = doc.blocks.get(name)
        except Exception:
            ed.message.emit(f"Blok bulunamadı: {name}")
            return
        defs = [d for d in blk if d.dxftype() == "ATTDEF"]
        olds, news = [], []
        for ins in list(ed.space.query("INSERT")):
            if ins.dxf.name != name:
                continue
            values = {a.dxf.tag: a.dxf.text for a in ins.attribs}
            n = ins.copy()
            n.delete_all_attribs()
            n.add_auto_attribs({d.dxf.tag: values.get(d.dxf.tag, d.dxf.text) for d in defs})
            olds.append(ins)
            news.append(n)
        if news:
            ed.replace(olds, news, select_new=False)
        ed.message.emit(f"“{name}”: {len(news)} ekleme nitelik tanımıyla eşitlendi.")
        if ed.tool is self:
            ed.end_tool()

    def on_enter(self):
        self.ed.end_tool()


tools.TOOLS.update({"attsync": AttsyncTool})
