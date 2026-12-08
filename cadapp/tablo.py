"""Formüllü tablo (TABLO) ve veri çıkarma (blok sayımı / nitelikler → XLSX ya da çizimde tablo).

Tablo, çizimde sıradan geometri olarak durur (çizgiler + yazılar, tek blok): DWG/DXF'i açan herkes görür.
Hücre içerikleri ve formüller INSERT'ün genişletilmiş verisinde (XDATA, APPID ANARCOTABLO) JSON olarak saklanır;
TABLODUZENLE ile yeniden açılıp düzenlenir. Formüller: + - * / ( ), A1 başvuruları, A1:B5 aralıkları,
TOPLA/SUM, ORTALAMA/AVERAGE/ORT, MIN, MAX, SAYI/COUNT."""
import json
import math
import re
import zipfile
from xml.sax.saxutils import escape

from . import tools
from .modify import ModifyTool
from .tools import Tool

APPID = "ANARCOTABLO"
FUNCS = {"TOPLA": "sum", "SUM": "sum", "ORTALAMA": "avg", "ORT": "avg", "AVERAGE": "avg", "MIN": "min", "MAX": "max", "SAYI": "count", "COUNT": "count"}


# ---- hücre adresleri ----
def col_name(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_ref(ref):
    m = re.fullmatch(r"([A-Za-z]+)(\d+)", ref.strip())
    if not m:
        raise ValueError(f"Geçersiz başvuru: {ref}")
    c = 0
    for ch in m.group(1).upper():
        c = c * 26 + ord(ch) - 64
    return int(m.group(2)) - 1, c - 1


class FormulaError(Exception):
    pass


class Sheet:
    """cells: satır listesi (metin). Formüller '=' ile başlar; değerler gerektiğinde hesaplanır, döngü hata verir."""

    def __init__(self, cells):
        self.cells = cells
        self._cache, self._busy = {}, set()

    def raw(self, r, c):
        try:
            return self.cells[r][c]
        except IndexError:
            return ""

    def value(self, r, c):
        """Hücrenin değeri: sayı (float), metin (str) ya da None (boş). Hatalı formül FormulaError."""
        key = (r, c)
        if key in self._cache:
            return self._cache[key]
        t = str(self.raw(r, c)).strip()
        if t.startswith("="):
            if key in self._busy:
                raise FormulaError("Döngüsel başvuru")
            self._busy.add(key)
            try:
                v = _Parser(self, t[1:]).parse()
            finally:
                self._busy.discard(key)
        elif t == "":
            v = None
        else:
            try:
                v = float(t.replace(",", "."))
            except ValueError:
                v = t
        self._cache[key] = v
        return v

    def number(self, r, c):
        v = self.value(r, c)
        if v is None:
            return 0.0
        if isinstance(v, str):
            raise FormulaError(f"{col_name(c)}{r + 1} sayı değil")
        return v

    def display(self, r, c):
        try:
            v = self.value(r, c)
        except FormulaError as ex:
            return f"#HATA({ex})"
        except ZeroDivisionError:
            return "#SIFIRA BÖLME"
        return fmt(v)


def fmt(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return f"{v:.4f}".rstrip("0").rstrip(".")


class _Parser:
    TOK = re.compile(r"\s*(?:(\d+(?:[.,]\d+)?)|([A-Za-zÇĞİÖŞÜçğıöşü]+\d*(?::[A-Za-z]+\d+)?)|(.))")

    def __init__(self, sheet, text):
        self.s, self.toks, self.i = sheet, [], 0
        pos = 0
        text = text.strip()
        while pos < len(text):
            m = self.TOK.match(text, pos)
            if not m:
                break
            pos = m.end()
            if m.group(1):
                self.toks.append(("n", float(m.group(1).replace(",", "."))))
            elif m.group(2):
                self.toks.append(("id", m.group(2)))
            elif m.group(3).strip():
                self.toks.append(("op", m.group(3)))

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def parse(self):
        v = self.expr()
        if self.i != len(self.toks):
            raise FormulaError("Beklenmeyen ifade")
        return v

    def expr(self):
        v = self.term()
        while self.peek() in (("op", "+"), ("op", "-")):
            op = self.take()[1]
            r = self.term()
            v = v + r if op == "+" else v - r
        return v

    def term(self):
        v = self.unary()
        while self.peek() in (("op", "*"), ("op", "/")):
            op = self.take()[1]
            r = self.unary()
            v = v * r if op == "*" else v / r
        return v

    def unary(self):
        if self.peek() == ("op", "-"):
            self.take()
            return -self.unary()
        if self.peek() == ("op", "+"):
            self.take()
            return self.unary()
        return self.atom()

    def atom(self):
        k, v = self.take()
        if k == "n":
            return v
        if k == "op" and v == "(":
            r = self.expr()
            if self.take() != ("op", ")"):
                raise FormulaError("')' eksik")
            return r
        if k == "id":
            name = v.upper()
            if self.peek() == ("op", "("):
                fn = FUNCS.get(name)
                if fn is None:
                    raise FormulaError(f"Bilinmeyen işlev: {v}")
                self.take()
                args = []
                while True:
                    if self.peek() == ("op", ")"):
                        self.take()
                        break
                    args.append(self.arg())
                    k2 = self.take()
                    if k2 == ("op", ")"):
                        break
                    if k2 not in (("op", ","), ("op", ";")):
                        raise FormulaError("Ayraç hatalı")
                vals = [x for a in args for x in (a if isinstance(a, list) else [a])]
                nums = [x for x in vals if isinstance(x, (int, float))]
                if fn == "sum":
                    return float(sum(nums))
                if fn == "count":
                    return float(len(nums))
                if not nums:
                    return 0.0
                return {"avg": sum(nums) / len(nums), "min": min(nums), "max": max(nums)}[fn]
            if ":" in v:
                raise FormulaError("Aralık yalnız işlev içinde kullanılır")
            r, c = parse_ref(v)
            return self.s.number(r, c)
        raise FormulaError("İfade hatalı")

    def arg(self):
        k, v = self.peek()
        if k == "id" and ":" in v:
            self.take()
            a, b = v.split(":")
            (r0, c0), (r1, c1) = parse_ref(a), parse_ref(b)
            out = []
            for r in range(min(r0, r1), max(r0, r1) + 1):
                for c in range(min(c0, c1), max(c0, c1) + 1):
                    x = self.s.value(r, c)
                    if isinstance(x, (int, float)):
                        out.append(x)
            return out
        return self.expr()


# ---- geometri üretimi ----
def default_data(rows=4, cols=3, text_h=2.5):
    return {"cells": [["" for _ in range(cols)] for _ in range(rows)], "col_w": [text_h * 12] * cols, "row_h": text_h * 2.0, "text_h": text_h}


def normalize(data):
    rows = len(data["cells"])
    cols = max((len(r) for r in data["cells"]), default=0)
    data["cells"] = [list(r) + [""] * (cols - len(r)) for r in data["cells"]]
    cw = list(data.get("col_w") or [])
    data["col_w"] = (cw + [cw[-1] if cw else data["text_h"] * 12] * cols)[:cols]
    return rows, cols


def build_table(doc, space, data, insert, attribs=None):
    """Tabloyu yeni bir blok olarak üretir, INSERT ekler (sol-üst köşe = insert). INSERT döner."""
    normalize(data)
    rows, cols = len(data["cells"]), len(data["cells"][0]) if data["cells"] else 0
    th, rh, cw = data["text_h"], data["row_h"], data["col_w"]
    i = 1
    while f"TABLO_{i}" in doc.blocks:
        i += 1
    name = f"TABLO_{i}"
    blk = doc.blocks.new(name)
    W, H = sum(cw), rows * rh
    at = {"layer": "0"}
    xs = [0.0]
    for w in cw:
        xs.append(xs[-1] + w)
    for r in range(rows + 1):
        blk.add_line((0, -r * rh), (W, -r * rh), dxfattribs=at)
    for c in range(cols + 1):
        blk.add_line((xs[c], 0), (xs[c], -H), dxfattribs=at)
    sheet = Sheet(data["cells"])
    pad = th * 0.4
    for r in range(rows):
        for c in range(cols):
            txt = sheet.display(r, c)
            if not txt:
                continue
            numeric = isinstance(_safe(sheet, r, c), float)
            y = -r * rh - rh / 2
            if numeric:
                t = blk.add_text(txt, height=th, dxfattribs=at)
                t.set_placement((xs[c + 1] - pad, y), align=_align("MIDDLE_RIGHT"))
            else:
                t = blk.add_text(txt, height=th, dxfattribs=at)
                t.set_placement((xs[c] + pad, y), align=_align("MIDDLE_LEFT"))
    ins = space.add_blockref(name, (insert[0], insert[1]), dxfattribs=attribs or {})
    set_data(ins, data)
    return ins


def _align(name):
    from ezdxf.enums import TextEntityAlignment
    return getattr(TextEntityAlignment, name)


def _safe(sheet, r, c):
    try:
        return sheet.value(r, c)
    except Exception:
        return None


def set_data(ins, data):
    doc = ins.doc
    if APPID not in doc.appids:
        doc.appids.new(APPID)
    text = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    ins.set_xdata(APPID, [(1000, text[i:i + 250]) for i in range(0, len(text), 250)])


def get_data(ins):
    try:
        if not ins.has_xdata(APPID):
            return None
        return json.loads("".join(v for _c, v in ins.get_xdata(APPID)))
    except Exception:
        return None


# ---- XLSX (bağımlılıksız küçük yazıcı) ----
def write_xlsx(path, rows, sheet_name="Sayfa1"):
    """rows: satır listesi; hücre sayı ya da metin. Biçimsiz, tek sayfalık geçerli .xlsx."""
    def cell(r, c, v):
        ref = f"{col_name(c)}{r + 1}"
        if isinstance(v, bool):
            v = int(v)
        if isinstance(v, (int, float)) and not (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            return f'<c r="{ref}"><v>{v!r}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(str(v if v is not None else ""))}</t></is></c>'
    body = "".join(f'<row r="{r + 1}">' + "".join(cell(r, c, v) for c, v in enumerate(row)) + "</row>" for r, row in enumerate(rows))
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f"<sheetData>{body}</sheetData></worksheet>")
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
          f'<sheets><sheet name="{escape(sheet_name[:31])}" sheetId="1" r:id="rId1"/></sheets></workbook>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    wrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wrels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


# ---- veri çıkarma ----
def extract(doc, space, mode="summary", only=None):
    """Blok verisi. summary: [Blok adı, Adet] (+ nitelik etiketleri için ilk değer); detail: her yerleştirme bir satır + nitelik sütunları.
    only: işlenecek INSERT listesi (None: uzayın tümü). Dönüş: (başlık, satırlar)."""
    from .blockname import effective_name
    ins = [e for e in (only if only is not None else space) if e.dxftype() == "INSERT" and not effective_name(e).startswith(("*", "TABLO_"))]
    tags = sorted({a.dxf.tag for e in ins for a in e.attribs})
    if mode == "summary":
        counts = {}
        for e in ins:
            counts[effective_name(e)] = counts.get(effective_name(e), 0) + 1
        return ["Blok adı", "Adet"], [[n, float(c)] for n, c in sorted(counts.items(), key=lambda t: t[0].casefold())]
    head = ["Blok adı", "Katman", "X", "Y", "Ölçek", "Açı"] + tags
    rows = []
    for e in sorted(ins, key=lambda e: (effective_name(e).casefold(), e.dxf.insert.x, e.dxf.insert.y)):
        at = {a.dxf.tag: a.dxf.text for a in e.attribs}
        rows.append([effective_name(e), e.dxf.get("layer", "0"), round(e.dxf.insert.x, 4), round(e.dxf.insert.y, 4), round(e.dxf.get("xscale", 1.0), 6),
                     round(e.dxf.get("rotation", 0.0), 4)] + [at.get(t, "") for t in tags])
    return head, rows


# ---- araçlar ----
class TableTool(Tool):
    """TABLO: pencerede tabloyu tanımla, sonra sol-üst köşeyi tıkla."""
    NAME = "TABLO"

    def __init__(self, ed):
        super().__init__(ed)
        self.data = getattr(ed, "table_preset", None)       # veri çıkarmadan gelen hazır tablo
        ed.table_preset = None

    def begin(self):
        if self.data is None:
            self.ed.pending = ("table_new", None)
            self.ed.dialogRequested.emit("table_dialog")

    def prompt(self):
        return "TABLO  Sol-üst köşe noktası:" if self.data else "TABLO  Tablo tanımlanıyor…"

    def on_point(self, p):
        if self.data:
            ed, data = self.ed, self.data
            ed.add_entities(lambda sp, at: [build_table(ed.cad.doc, sp, data, p, {k: v for k, v in at.items() if k in ("layer", "color")})])
            ed.cad.modified = True
            ed.end_tool()

    def on_enter(self):
        self.ed.end_tool()


class TableEditTool(ModifyTool):
    NAME = "TABLO DÜZENLE"

    def ready(self):
        tbl = [e for e in self.sel if e.dxftype() == "INSERT" and get_data(e) is not None]
        if not tbl:
            self.ed.message.emit("Seçimde AnarcoCAD tablosu yok.")
            self.ed.end_tool()
            return
        self.ed.pending = ("table_edit", tbl[0])
        self.ed.dialogRequested.emit("table_dialog")


class ExtractTool(Tool):
    NAME = "VERİ ÇIKAR"

    def begin(self):
        self.ed.dialogRequested.emit("extract_dialog")
        self.ed.end_tool()


def table_dialog(parent, ed):
    """pending: ('table_new', None) → TableTool'a veri verir; ('table_edit', insert) → INSERT'ü yeniden üretir."""
    from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox, QTableWidget,
                                   QTableWidgetItem, QVBoxLayout)
    kind, src = ed.pending or (None, None)
    ed.pending = None
    if kind is None:
        return
    data = json.loads(json.dumps(get_data(src))) if kind == "table_edit" else default_data(5, 4, max(ed.dim.text_h, 1.0))
    normalize(data)
    dlg = QDialog(parent)
    dlg.setWindowTitle("Tablo")
    dlg.resize(760, 520)
    lay = QVBoxLayout(dlg)
    top = QHBoxLayout(); lay.addLayout(top)
    sr, sc = QSpinBox(), QSpinBox()
    sr.setRange(1, 200); sc.setRange(1, 40)
    th, cw, rh = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
    for s in (th, cw, rh):
        s.setRange(0.001, 1e6); s.setDecimals(3)
    top.addWidget(QLabel("Satır")); top.addWidget(sr); top.addWidget(QLabel("Sütun")); top.addWidget(sc)
    top.addWidget(QLabel("Yazı yük.")); top.addWidget(th); top.addWidget(QLabel("Sütun gen.")); top.addWidget(cw); top.addWidget(QLabel("Satır yük.")); top.addWidget(rh)
    tab = QTableWidget()
    lay.addWidget(tab)
    lab = QLabel("Formül örnekleri: =A1+B1*2   =TOPLA(A1:A4)   =ORT(B1:B3)   =MAX(A1:C1)")
    lay.addWidget(lab)
    rows0, cols0 = len(data["cells"]), len(data["cells"][0])
    sr.setValue(rows0); sc.setValue(cols0); th.setValue(data["text_h"]); rh.setValue(data["row_h"]); cw.setValue(data["col_w"][0])
    busy = [False]

    def build():
        busy[0] = True
        r, c = sr.value(), sc.value()
        tab.setRowCount(r); tab.setColumnCount(c)
        tab.setHorizontalHeaderLabels([col_name(i) for i in range(c)]); tab.setVerticalHeaderLabels([str(i + 1) for i in range(r)])
        for i in range(r):
            for j in range(c):
                if tab.item(i, j) is None:
                    v = data["cells"][i][j] if i < len(data["cells"]) and j < len(data["cells"][i]) else ""
                    tab.setItem(i, j, QTableWidgetItem(str(v)))
        busy[0] = False

    def collect():
        return [[(tab.item(i, j).text() if tab.item(i, j) else "") for j in range(tab.columnCount())] for i in range(tab.rowCount())]

    def show_value():
        r, c = tab.currentRow(), tab.currentColumn()
        if r >= 0 and c >= 0:
            lab.setText(f"{col_name(c)}{r + 1} = {Sheet(collect()).display(r, c)}")
    sr.valueChanged.connect(lambda _v: build()); sc.valueChanged.connect(lambda _v: build())
    tab.currentCellChanged.connect(lambda *_: show_value()); tab.itemChanged.connect(lambda _i: show_value() if not busy[0] else None)
    build()
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
    lay.addWidget(bb)
    if not dlg.exec():
        if kind == "table_new":
            ed.end_tool()
        return
    new = {"cells": collect(), "col_w": [cw.value()] * sc.value(), "row_h": rh.value(), "text_h": th.value()}
    if kind == "table_new":
        if isinstance(ed.tool, TableTool):
            ed.tool.data = new
            ed.toolChanged.emit()
        return
    # düzenleme: yeni blok + yeni INSERT, eskisi geri alınabilsin diye bırakılır
    old_ins = src
    pt = (old_ins.dxf.insert.x, old_ins.dxf.insert.y)
    attribs = {k: old_ins.dxf.get(k) for k in ("layer", "color") if old_ins.dxf.hasattr(k)}
    n = build_table(ed.cad.doc, ed.space, new, pt, attribs)
    ed.space.unlink_entity(n)
    ed.replace([old_ins], [n], select_new=False)
    ed.cad.modified = True
    ed.end_tool()


def extract_dialog(parent, ed):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout
    dlg = QDialog(parent)
    dlg.setWindowTitle("Veri çıkar")
    f = QFormLayout(dlg)
    mode = QComboBox(); mode.addItem("Blok sayımı (ad, adet)", "summary"); mode.addItem("Ayrıntılı (her blok bir satır, nitelikler dahil)", "detail")
    sel = QCheckBox("Yalnız seçili nesneler"); sel.setEnabled(bool(ed.selection)); sel.setChecked(bool(ed.selection))
    out = QComboBox(); out.addItem("XLSX dosyasına yaz", "xlsx"); out.addItem("Çizime tablo olarak ekle", "table")
    f.addRow("İçerik", mode); f.addRow(sel); f.addRow("Çıktı", out)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); f.addRow(bb)
    if not dlg.exec():
        return
    head, rows = extract(ed.cad.doc, ed.space, mode.currentData(), list(ed.selection) if sel.isChecked() else None)
    if not rows:
        ed.message.emit("Çıkarılacak blok bulunamadı.")
        return
    if out.currentData() == "xlsx":
        base = str(ed.cad.path.with_suffix("")) + "_veri.xlsx" if ed.cad.path else "veri.xlsx"
        path, _ = QFileDialog.getSaveFileName(parent, "XLSX olarak kaydet", base, "Excel (*.xlsx)")
        if path:
            write_xlsx(path, [head] + rows)
            ed.message.emit(f"{len(rows)} satır yazıldı: {path}")
    else:
        data = {"cells": [list(map(fmt_cell, head))] + [[fmt_cell(v) for v in r] for r in rows], "text_h": max(ed.dim.text_h, 1.0), "row_h": max(ed.dim.text_h, 1.0) * 2}
        data["col_w"] = [data["text_h"] * max(10, min(30, max(len(str(r[i])) for r in [head] + rows) + 3)) * 0.7 for i in range(len(head))]
        ed.table_preset = data
        ed.start_tool("table")


def fmt_cell(v):
    return fmt(float(v)) if isinstance(v, (int, float)) else str(v)


tools.TOOLS.update({"table": TableTool, "tableedit": TableEditTool, "extract": ExtractTool})


# ---- veri bağlantısı (DATALINK): XLSX / CSV dosyasına bağlı tablo ----
def _xlsx_rows(path, sheet=None):
    """Bağımlılıksız XLSX okuyucu: [[hücre metni]] (formüllerin kayıtlı sonucu okunur). sheet: ad ya da None (ilk sayfa)."""
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        sheets = wb.findall("m:sheets/m:sheet", ns)
        if not sheets:
            return []
        target = None
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels")) if "xl/_rels/workbook.xml.rels" in names else None
        chosen = next((s for s in sheets if sheet and s.get("name") == sheet), sheets[0])
        rid = chosen.get(f"{{{ns['r']}}}id")
        if rels is not None:
            for r in rels:
                if r.get("Id") == rid:
                    target = r.get("Target")
        if target is None:
            target = "worksheets/sheet1.xml"
        target = target.lstrip("/")
        part = target if target.startswith("xl/") else "xl/" + target
        root = ET.fromstring(z.read(part))
    grid = {}
    maxr = maxc = 0
    for row in root.iter(f"{{{ns['m']}}}row"):
        for c in row.findall("m:c", ns):
            r, col = parse_ref(c.get("r"))
            t = c.get("t")
            v = c.find("m:v", ns)
            fo = c.find("m:f", ns)
            if (v is None or v.text is None) and fo is not None and fo.text:
                val = "=" + fo.text.replace("SUM(", "TOPLA(").replace("AVERAGE(", "ORT(")    # kayıtlı sonuç yok: formülü tablo hesaplar
            elif t == "s" and v is not None:
                val = shared[int(v.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(f"{{{ns['m']}}}t"))
            elif v is not None and v.text is not None:
                val = v.text
                try:
                    val = fmt(float(val))
                except ValueError:
                    pass
            else:
                val = ""
            grid[(r, col)] = val
            maxr, maxc = max(maxr, r + 1), max(maxc, col + 1)
    return [[grid.get((r, c), "") for c in range(maxc)] for r in range(maxr)]


def read_table_file(path, sheet=None):
    import csv
    p = str(path)
    if p.lower().endswith(".xlsx"):
        rows = _xlsx_rows(p, sheet)
    else:
        with open(p, encoding="utf-8-sig", newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
            except csv.Error:
                dialect = csv.excel
            rows = [list(r) for r in csv.reader(f, dialect)]
    while rows and not any(str(x).strip() for x in rows[-1]):
        rows.pop()
    return rows[:500]


def linked_data(path, text_h, sheet=None):
    rows = read_table_file(path, sheet)
    if not rows:
        raise ValueError("Dosyada veri yok.")
    cols = max(len(r) for r in rows)
    rows = [list(map(str, r)) + [""] * (cols - len(r)) for r in rows]
    widths = [text_h * 0.75 * max(8, min(40, max(len(r[i]) for r in rows) + 2)) for i in range(cols)]
    return {"cells": rows, "col_w": widths, "row_h": text_h * 2.0, "text_h": text_h, "link": {"path": str(path), "sheet": sheet}}


def update_links(ed, base_dir=None):
    """Bağlı tabloları dosyalarından yeniler. (güncellenen, iletiler)."""
    from pathlib import Path
    olds, news, msgs = [], [], []
    for e in list(ed.space):
        if e.dxftype() != "INSERT":
            continue
        d = get_data(e)
        if not d or not d.get("link"):
            continue
        p = Path(d["link"]["path"])
        if not p.exists() and base_dir is not None and (Path(base_dir) / p.name).exists():
            p = Path(base_dir) / p.name
        if not p.exists():
            msgs.append(f"Bağlı dosya bulunamadı: {d['link']['path']}")
            continue
        try:
            nd = linked_data(p, d.get("text_h", 2.5), d["link"].get("sheet"))
        except Exception as ex:
            msgs.append(f"{p.name} okunamadı: {ex}")
            continue
        if nd["cells"] == d["cells"]:
            continue
        nd["col_w"] = d.get("col_w") if len(d.get("col_w") or []) == len(nd["cells"][0]) else nd["col_w"]
        nd["row_h"] = d.get("row_h", nd["row_h"])
        attribs = {k: e.dxf.get(k) for k in ("layer", "color") if e.dxf.hasattr(k)}
        n = build_table(ed.cad.doc, ed.space, nd, (e.dxf.insert.x, e.dxf.insert.y), attribs)
        ed.space.unlink_entity(n)
        olds.append(e)
        news.append(n)
        msgs.append(f"Tablo güncellendi: {p.name}")
    if olds:
        ed.replace(olds, news, select_new=False)
    return len(olds), msgs


class DataLinkTool(Tool):
    NAME = "VERİ BAĞLANTISI"

    def __init__(self, ed):
        super().__init__(ed)
        self.data = None

    def begin(self):
        self.ed.dialogRequested.emit("datalink_dialog")

    def prompt(self):
        return "DATALINK  Tablonun sol-üst köşesi:" if self.data else "DATALINK  Dosya seçiliyor…"

    def on_point(self, p):
        if self.data:
            ed, data = self.ed, self.data
            ed.add_entities(lambda sp, at: [build_table(ed.cad.doc, sp, data, p, {k: v for k, v in at.items() if k in ("layer", "color")})])
            ed.message.emit("Bağlı tablo eklendi. Dosya değişince DATALINKUPDATE (DLU).")
            ed.end_tool()


class DataLinkUpdateTool(Tool):
    def begin(self):
        n, msgs = update_links(self.ed, self.ed.cad.path.parent if self.ed.cad.path else None)
        for m in msgs:
            self.ed.message.emit(m)
        if not msgs:
            self.ed.message.emit("Güncellenecek bağlı tablo yok (ya da dosyalar değişmemiş).")
        self.ed.end_tool()


def datalink_dialog(parent, ed):
    from PySide6.QtWidgets import QFileDialog, QInputDialog
    path, _ = QFileDialog.getOpenFileName(parent, "Bağlanacak tablo dosyası", str(ed.cad.path.parent) if ed.cad.path else "", "Tablolar (*.xlsx *.csv *.txt)")
    if not path:
        ed.end_tool()
        return
    sheet = None
    if path.lower().endswith(".xlsx"):
        try:
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(path) as z:
                wb = ET.fromstring(z.read("xl/workbook.xml"))
            names = [s.get("name") for s in wb.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet")]
            if len(names) > 1:
                sheet, ok = QInputDialog.getItem(parent, "Sayfa", "Hangi sayfa?", names, 0, False)
                if not ok:
                    ed.end_tool()
                    return
        except Exception:
            pass
    try:
        data = linked_data(path, max(ed.dim.text_h, 1.0), sheet)
    except Exception as ex:
        ed.message.emit(f"Okunamadı: {ex}")
        ed.end_tool()
        return
    if isinstance(ed.tool, DataLinkTool):
        ed.tool.data = data
        ed.toolChanged.emit()


tools.TOOLS.update({"datalink": DataLinkTool, "datalinkupdate": DataLinkUpdateTool})
