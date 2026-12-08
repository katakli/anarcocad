"""PDF içe aktarma (PDFIMPORT): vektör PDF'teki çizgi, eğri ve dikdörtgenleri çizim nesnesine çevirir.

Bağımlılıksız küçük bir PDF okuyucu: nesneler (nesne akışları dahil) taranır, sayfa ağacı izlenir, içerik akışı
(FlateDecode) çözülüp grafik işleçleri (q Q cm m l c v y h re S s f F f* B B* b b* n w RG rg K k G g Do) yorumlanır.
Bezier eğrileri kısa doğru parçalarına bölünür. Yazılar (font glifleri) alınmaz; taranmış (resim) PDF'te çıkacak bir şey yoktur.
Birim: 1 pt = 25.4/72 mm; 'scale' ile çarpılır (ör. 1:50 basılmış paftayı gerçek boyuta getirmek için 50)."""
import math
import re
import zlib

from . import tools
from .tools import Tool

PT_MM = 25.4 / 72.0


# ---- PDF sözdizimi ----
class Ref:
    __slots__ = ("num",)

    def __init__(self, num):
        self.num = num

    def __repr__(self):
        return f"Ref({self.num})"


class Name(str):
    pass


_WS = b" \t\r\n\f\x00"
_DELIM = b"()<>[]{}/%"


class Lexer:
    def __init__(self, data, pos=0):
        self.d, self.p = data, pos

    def skip(self):
        d, n = self.d, len(self.d)
        while self.p < n:
            c = d[self.p]
            if c in _WS:
                self.p += 1
            elif c == 0x25:  # %
                while self.p < n and d[self.p] not in b"\r\n":
                    self.p += 1
            else:
                break

    def token(self):
        """Tek bir nesne ya da işleç (bytes) döndürür; sonda None."""
        self.skip()
        d = self.d
        if self.p >= len(d):
            return None
        c = d[self.p]
        if c == 0x2F:  # /
            m = re.compile(rb"/([^\s()<>\[\]{}/%]*)").match(d, self.p)
            self.p = m.end()
            name = re.sub(rb"#([0-9A-Fa-f]{2})", lambda x: bytes([int(x.group(1), 16)]), m.group(1))
            return Name(name.decode("latin-1"))
        if c == 0x28:  # ( dize
            depth, i, out = 1, self.p + 1, bytearray()
            while i < len(d) and depth:
                ch = d[i]
                if ch == 0x5C:
                    i += 1
                    out.append(d[i] if i < len(d) else 0)
                elif ch == 0x28:
                    depth += 1; out.append(ch)
                elif ch == 0x29:
                    depth -= 1
                    if depth:
                        out.append(ch)
                else:
                    out.append(ch)
                i += 1
            self.p = i
            return bytes(out)
        if d.startswith(b"<<", self.p):
            self.p += 2
            out = {}
            while True:
                k = self.token()
                if k is None or k == b">>":
                    return out
                out[k] = self.value()
        if c == 0x3C:  # <hex>
            j = d.index(b">", self.p)
            h = re.sub(rb"\s", b"", d[self.p + 1:j])
            self.p = j + 1
            return bytes.fromhex((h + b"0" if len(h) % 2 else h).decode())
        if d.startswith(b">>", self.p):
            self.p += 2
            return b">>"
        if c == 0x5B:  # [
            self.p += 1
            out = []
            while True:
                v = self.value()
                if v is None or v == b"]":
                    return out
                out.append(v)
        if c in b"]{}":
            self.p += 1
            return bytes([c])
        m = re.compile(rb"[+-]?(\d+\.?\d*|\.\d+)").match(d, self.p)
        if m and (m.end() >= len(d) or d[m.end()] in _WS + _DELIM):
            self.p = m.end()
            s = m.group(0)
            return float(s) if b"." in s else int(s)
        m = re.compile(rb"[^\s()<>\[\]{}/%]+").match(d, self.p)
        self.p = m.end() if m else self.p + 1
        return m.group(0) if m else b""

    def value(self):
        """Bir değer okur; 'N G R' başvurusunu birleştirir."""
        v = self.token()
        if isinstance(v, int) and not isinstance(v, bool):
            save = self.p
            g = self.token()
            if isinstance(g, int):
                r = self.token()
                if r == b"R":
                    return Ref(v)
            self.p = save
        return v


def _decode(dic, raw):
    f = dic.get("Filter")
    fl = f if isinstance(f, list) else ([f] if f else [])
    for x in fl:
        if x == "FlateDecode":
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                raw = zlib.decompressobj().decompress(raw)
            parms = dic.get("DecodeParms")
            if isinstance(parms, dict) and parms.get("Predictor", 1) >= 10:
                raw = _png_unpredict(raw, parms.get("Columns", 1))
        elif x in ("ASCIIHexDecode", "AHx"):
            raw = bytes.fromhex(re.sub(rb"[\s>]", b"", raw).decode())
        else:
            raise ValueError(f"Desteklenmeyen akış süzgeci: {x}")
    return raw


def _png_unpredict(data, cols):
    out, prev, row = bytearray(), bytearray(cols), cols + 1
    for i in range(0, len(data), row):
        t, line = data[i], bytearray(data[i + 1:i + row])
        for j in range(len(line)):
            left = line[j - 1] if j else 0
            if t == 1:
                line[j] = (line[j] + left) & 255
            elif t == 2:
                line[j] = (line[j] + prev[j]) & 255
            elif t == 3:
                line[j] = (line[j] + (left + prev[j]) // 2) & 255
            elif t == 4:
                a, b, c = left, prev[j], prev[j - 1] if j else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[j] = (line[j] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    return bytes(out)


class PDF:
    """Nesne tablosunu dosyayı tarayarak kurar (bozuk xref'e dayanıklı)."""

    def __init__(self, data):
        if not data.startswith(b"%PDF"):
            raise ValueError("PDF dosyası değil.")
        if b"/Encrypt" in data:
            raise ValueError("Şifreli PDF desteklenmiyor.")
        self.d = data
        self.objs = {}
        for m in re.finditer(rb"(?<![0-9])(\d+)\s+(\d+)\s+obj\b", data):
            self.objs[int(m.group(1))] = ("raw", m.end())
        for num in list(self.objs):
            o = self.get(num)
            if isinstance(o, tuple) and o[0].get("Type") == "ObjStm":
                self._objstm(o)

    def _objstm(self, st):
        dic, raw = st
        data = _decode(dic, raw)
        n, first = dic.get("N", 0), dic.get("First", 0)
        lx = Lexer(data)
        heads = [(lx.token(), lx.token()) for _ in range(n)]
        for num, off in heads:
            if isinstance(num, int) and num not in self.objs:
                self.objs[num] = ("val", Lexer(data, first + off).value())

    def get(self, num):
        ent = self.objs.get(num)
        if ent is None:
            return None
        kind, v = ent
        if kind == "val":
            return v
        lx = Lexer(self.d, v)
        val = lx.value()
        if isinstance(val, dict):
            lx.skip()
            if self.d.startswith(b"stream", lx.p):
                p = lx.p + 6
                if self.d[p:p + 2] == b"\r\n":
                    p += 2
                elif self.d[p:p + 1] in (b"\n", b"\r"):
                    p += 1
                ln = self.r(val.get("Length"))
                if not isinstance(ln, int) or self.d[p + ln:p + ln + 20].lstrip()[:9] != b"endstream":
                    ln = self.d.index(b"endstream", p) - p
                val = (val, self.d[p:p + ln])
        self.objs[num] = ("val", val)
        return val

    def r(self, v):
        return self.get(v.num) if isinstance(v, Ref) else v

    def pages(self):
        roots = [self.r(o) for n in list(self.objs) for o in [self.get(n)] if isinstance(o, dict) and o.get("Type") == "Catalog"]
        out = []

        def walk(node, inherited):
            node = self.r(node)
            if isinstance(node, tuple):
                node = node[0]
            if not isinstance(node, dict):
                return
            inh = dict(inherited)
            for k in ("MediaBox", "Resources", "CropBox", "Rotate"):
                if k in node:
                    inh[k] = node[k]
            if node.get("Type") == "Pages" or "Kids" in node:
                for k in self.r(node.get("Kids", [])):
                    walk(k, inh)
            else:
                p = dict(node)
                for k, v in inh.items():
                    p.setdefault(k, v)
                out.append(p)
        if roots:
            walk(roots[0].get("Pages"), {})
        return out

    def stream_bytes(self, v):
        v = self.r(v)
        if isinstance(v, list):
            return b"\n".join(self.stream_bytes(x) for x in v)
        if isinstance(v, tuple):
            return _decode(v[0], v[1])
        return b""


# ---- içerik akışı yorumlayıcısı ----
def _mul(a, b):
    """a·b (PDF 6'lı matrisler: [a b c d e f])."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _bez(p0, p1, p2, p3, n):
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def _rgb_aci(r, g, b):
    from ezdxf import colors
    if max(r, g, b) < 0.08:
        return 7
    q = tuple(int(round(v * 255)) for v in (r, g, b))
    basic = {(255, 0, 0): 1, (255, 255, 0): 2, (0, 255, 0): 3, (0, 255, 255): 4, (0, 0, 255): 5, (255, 0, 255): 6, (255, 255, 255): 7,
             (128, 128, 128): 8, (192, 192, 192): 9}
    return basic.get(q) or colors.rgb2int(q)


def interpret(pdf, content, resources, ctm, out, depth=0, include_fills=True):
    """İçerik akışını yorumlar; out'a {'pts': [...], 'closed': bool, 'rgb': (r,g,b), 'w': kalınlık(pt), 'fill': bool} ekler."""
    if depth > 8:
        return
    resources = pdf.r(resources) or {}
    xobjs = pdf.r(resources.get("XObject", {})) or {}
    lx = Lexer(content)
    stack = []
    gs = {"ctm": ctm, "w": 1.0, "rs": (0, 0, 0), "rf": (0, 0, 0)}
    gstack = []
    subpaths, cur, start = [], None, None

    def T(x, y):
        m = gs["ctm"]
        return (m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5])

    def flush(stroke, fill, close_all=False):
        nonlocal subpaths, cur
        if cur:
            subpaths.append(cur)
        scale = math.sqrt(abs(gs["ctm"][0] * gs["ctm"][3] - gs["ctm"][1] * gs["ctm"][2])) or 1.0
        for sp in subpaths:
            pts, closed = sp["pts"], sp["closed"] or close_all or (fill and not stroke)
            if len(pts) < 2:
                continue
            if stroke or (fill and include_fills):
                out.append({"pts": pts, "closed": closed, "rgb": gs["rs"] if stroke else gs["rf"], "w": gs["w"] * scale, "fill": fill and not stroke})
        subpaths, cur = [], None

    in_text = False
    while True:
        t = lx.token()
        if t is None:
            break
        if not isinstance(t, bytes) or t in (b"]", b">>"):
            stack.append(t)
            continue
        op, a = t, stack
        stack = []
        if op == b"BT":
            in_text = True
            continue
        if op == b"ET":
            in_text = False
            continue
        if op == b"BI":                                             # satır içi resim: ID … EI atla
            j = content.find(b"EI", lx.p)
            while j != -1 and not (content[j - 1:j] in (b" ", b"\n", b"\r") and content[j + 2:j + 3] in (b"", b" ", b"\n", b"\r")):
                j = content.find(b"EI", j + 2)
            lx.p = len(content) if j == -1 else j + 2
            continue
        if in_text:
            continue
        try:
            if op == b"q":
                gstack.append(dict(gs))
            elif op == b"Q":
                if gstack:
                    gs = gstack.pop()
            elif op == b"cm" and len(a) >= 6:
                gs["ctm"] = _mul(tuple(float(x) for x in a[-6:]), gs["ctm"])
            elif op == b"w" and a:
                gs["w"] = float(a[-1])
            elif op == b"RG" and len(a) >= 3:
                gs["rs"] = tuple(float(x) for x in a[-3:])
            elif op == b"rg" and len(a) >= 3:
                gs["rf"] = tuple(float(x) for x in a[-3:])
            elif op in (b"G", b"g") and a:
                v = float(a[-1]); gs["rs" if op == b"G" else "rf"] = (v, v, v)
            elif op in (b"K", b"k") and len(a) >= 4:
                c, m_, y, k = (float(x) for x in a[-4:])
                gs["rs" if op == b"K" else "rf"] = ((1 - c) * (1 - k), (1 - m_) * (1 - k), (1 - y) * (1 - k))
            elif op == b"m" and len(a) >= 2:
                if cur:
                    subpaths.append(cur)
                start = T(float(a[-2]), float(a[-1]))
                cur = {"pts": [start], "closed": False, "u": (float(a[-2]), float(a[-1]))}
            elif op == b"l" and len(a) >= 2 and cur:
                cur["pts"].append(T(float(a[-2]), float(a[-1]))); cur["u"] = (float(a[-2]), float(a[-1]))
            elif op in (b"c", b"v", b"y") and cur:
                v = [float(x) for x in a]
                u0 = cur["u"]
                if op == b"c" and len(v) >= 6:
                    p1, p2, p3 = (v[-6], v[-5]), (v[-4], v[-3]), (v[-2], v[-1])
                elif op == b"v" and len(v) >= 4:
                    p1, p2, p3 = u0, (v[-4], v[-3]), (v[-2], v[-1])
                elif len(v) >= 4:
                    p1, p2, p3 = (v[-4], v[-3]), (v[-2], v[-1]), (v[-2], v[-1])
                else:
                    continue
                L = math.dist(u0, p1) + math.dist(p1, p2) + math.dist(p2, p3)
                n = max(4, min(32, int(L * math.sqrt(abs(gs["ctm"][0] * gs["ctm"][3])) / 3)))
                cur["pts"] += [T(*q) for q in _bez(u0, p1, p2, p3, n)]
                cur["u"] = p3
            elif op == b"h" and cur:
                cur["closed"] = True
            elif op == b"re" and len(a) >= 4:
                if cur:
                    subpaths.append(cur)
                x, y, w, h = (float(q) for q in a[-4:])
                subpaths.append({"pts": [T(x, y), T(x + w, y), T(x + w, y + h), T(x, y + h)], "closed": True})
                cur = None
            elif op in (b"S", b"s"):
                if op == b"s" and cur:
                    cur["closed"] = True
                flush(True, False)
            elif op in (b"f", b"F", b"f*"):
                flush(False, True)
            elif op in (b"B", b"B*", b"b", b"b*"):
                flush(True, True, op in (b"b", b"b*"))
            elif op == b"n":
                subpaths, cur = [], None
            elif op == b"Do" and a:
                xo = pdf.r(xobjs.get(a[-1]))
                if isinstance(xo, tuple) and xo[0].get("Subtype") == "Form":
                    d = xo[0]
                    m = tuple(float(x) for x in d.get("Matrix", [1, 0, 0, 1, 0, 0]))
                    interpret(pdf, _decode(d, xo[1]), d.get("Resources", resources), _mul(m, gs["ctm"]), out, depth + 1, include_fills)
        except (ValueError, TypeError, IndexError):
            continue


def read_pdf(path, page=1, include_fills=False):
    """[(yol sözlükleri)], sayfa boyu (pt), sayfa sayısı."""
    with open(path, "rb") as f:
        pdf = PDF(f.read())
    pages = pdf.pages()
    if not pages:
        raise ValueError("PDF'te sayfa bulunamadı.")
    pg = pages[max(0, min(page, len(pages)) - 1)]
    mb = [float(x) for x in pdf.r(pg.get("MediaBox", [0, 0, 612, 792]))]
    out = []
    interpret(pdf, pdf.stream_bytes(pg.get("Contents")), pg.get("Resources", {}), (1, 0, 0, 1, -mb[0], -mb[1]), out, 0, include_fills)
    W, H = mb[2] - mb[0], mb[3] - mb[1]
    rot = int(pdf.r(pg.get("Rotate", 0)) or 0) % 360
    if rot in (90, 180, 270):                                   # sayfa ekranda saat yönünde döndürülerek gösterilir
        f = {90: lambda x, y: (y, W - x), 180: lambda x, y: (W - x, H - y), 270: lambda x, y: (H - y, x)}[rot]
        for p in out:
            p["pts"] = [f(x, y) for x, y in p["pts"]]
        if rot != 180:
            W, H = H, W
    return out, (W, H), len(pages)


def _simplify(pts, tol=1e-6):
    o = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, o[-1]) > tol:
            o.append(p)
    return o


def to_entities(paths, insert=(0.0, 0.0), scale=1.0, unit_mm=1.0, keep_color=True):
    """Yol listesini (sp, attribs) → nesne listesi üreten bir 'build' işlevine çevirir. scale: gerçek/basılı oranı; unit_mm: 1 çizim birimi kaç mm."""
    k = PT_MM * scale / unit_mm
    ix, iy = insert

    def build(sp, at):
        made = []
        for p in paths:
            pts = _simplify([(ix + x * k, iy + y * k) for x, y in p["pts"]], 1e-9 * max(k, 1))
            closed = p["closed"]
            if closed and len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-9 * max(k, 1):
                pts.pop()
            if len(pts) < 2:
                continue
            a = dict(at)
            if keep_color:
                c = _rgb_aci(*p["rgb"])
                if isinstance(c, int) and c > 255:
                    a["true_color"] = c
                elif c != 7:
                    a["color"] = c
            if len(pts) == 2 and not closed:
                made.append(sp.add_line(pts[0], pts[1], dxfattribs=a))
            else:
                made.append(sp.add_lwpolyline(pts, close=closed, dxfattribs=a))
        return made
    return build


class PdfImportTool(Tool):
    NAME = "PDF İÇE AKTAR"

    def __init__(self, ed):
        super().__init__(ed)
        self.paths = None
        self.scale = 1.0

    def begin(self):
        self.ed.dialogRequested.emit("pdfimport_dialog")

    def prompt(self):
        return f"PDFIMPORT  Ekleme noktası (sol-alt köşe), ölçek {self.scale:g} (sayı yazarak değiştir):" if self.paths else "PDFIMPORT  Dosya seçiliyor…"

    def on_text(self, text):
        try:
            v = float(text.strip().replace(",", "."))
            if v > 0:
                self.scale = v
                self.ed.toolChanged.emit()
                return
        except ValueError:
            pass
        self.ed.message.emit("Ölçek için pozitif sayı yazın.")

    def on_point(self, p):
        if not self.paths:
            return
        from .printing import UNIT_MM
        ed = self.ed
        build = to_entities(self.paths, p, self.scale, UNIT_MM.get(ed.dim.unit, 1.0))
        made = ed.add_entities(build)
        ed.message.emit(f"PDF'ten {len(made)} nesne alındı.")
        ed.end_tool()


def pdfimport_dialog(parent, ed):
    from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QLineEdit, QSpinBox
    path, _ = QFileDialog.getOpenFileName(parent, "PDF içe aktar", str(ed.cad.path.parent) if ed.cad.path else "", "PDF (*.pdf)")
    if not path:
        ed.end_tool()
        return
    dlg = QDialog(parent)
    dlg.setWindowTitle("PDF içe aktar")
    f = QFormLayout(dlg)
    pg = QSpinBox(); pg.setRange(1, 9999); f.addRow("Sayfa:", pg)
    sc = QLineEdit("1"); f.addRow("Ölçek (1:N basılmışsa N):", sc)
    fills = QCheckBox("Dolguları da al (yazı glifleri de dolgudur)"); f.addRow(fills)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); f.addRow(bb)
    if not dlg.exec():
        ed.end_tool()
        return
    try:
        paths, size, n = read_pdf(path, pg.value(), fills.isChecked())
    except Exception as ex:
        ed.message.emit(f"PDF okunamadı: {ex}")
        ed.end_tool()
        return
    if not paths:
        ed.message.emit("Bu sayfada vektör çizgi yok (taranmış resim ya da yalnız yazı olabilir).")
        ed.end_tool()
        return
    if isinstance(ed.tool, PdfImportTool):
        try:
            ed.tool.scale = max(float(sc.text().replace(",", ".")), 1e-9)
        except ValueError:
            pass
        ed.tool.paths = paths
        ed.message.emit(f"{len(paths)} yol okundu (sayfa {pg.value()}/{n}).")
        ed.toolChanged.emit()


tools.TOOLS.update({"pdfimport": PdfImportTool})
