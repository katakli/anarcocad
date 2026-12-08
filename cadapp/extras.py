"""Ek araçlar: gizle/izole et, benzerini seç, hızlı seç (QSELECT), uzat/kısalt (LENGTHEN), çakışanları sil (OVERKILL)."""
import math

from ezdxf.entities import Arc, Line, LWPolyline
from ezdxf.math import Vec3

from . import tools
from .modify import EPS, ModifyTool, xy
from .tools import Tool

TYPE_NAMES = {"LINE": "Çizgi", "LWPOLYLINE": "Polilin", "POLYLINE": "Polilin (3B/eski)", "CIRCLE": "Daire", "ARC": "Yay", "ELLIPSE": "Elips",
              "SPLINE": "Spline", "TEXT": "Yazı", "MTEXT": "Çok satırlı yazı", "INSERT": "Blok", "DIMENSION": "Ölçü", "HATCH": "Tarama",
              "POINT": "Nokta", "SOLID": "Dolu", "XLINE": "Yardımcı doğru", "RAY": "Işın", "LEADER": "Leader", "ATTDEF": "Nitelik tanımı",
              "MLINE": "Çoklu çizgi", "IMAGE": "Resim", "VIEWPORT": "Pencere"}


def type_name(t):
    return TYPE_NAMES.get(t, t)


# ---- görünürlük: gizle / izole et ----
def _hidden_copy(e, hide):
    n = e.copy()
    n.dxf.invisible = 1 if hide else 0
    return n


def is_hidden(e):
    return bool(e.dxf.get("invisible", 0))


class HideTool(ModifyTool):
    NAME = "NESNELERİ GİZLE"

    def ready(self):
        sel = [e for e in self.sel if e.is_alive and not is_hidden(e)]
        if sel:
            self.ed.replace(sel, [_hidden_copy(e, True) for e in sel], select_new=False)
            self.ed.message.emit(f"{len(sel)} nesne gizlendi. Geri getirmek için UNISO.")
        self.ed.end_tool()


class IsolateTool(ModifyTool):
    NAME = "NESNELERİ İZOLE ET"

    def ready(self):
        keep = {id(e) for e in self.sel}
        others = [e for e in self.ed.space if id(e) not in keep and not is_hidden(e) and e.dxftype() != "VIEWPORT"]
        if others:
            self.ed.replace(others, [_hidden_copy(e, True) for e in others], select_new=False)
        self.ed.message.emit(f"{len(others)} nesne gizlendi, {len(keep)} nesne izole edildi. Geri getirmek için UNISO.")
        self.ed.end_tool()


class UnisolateTool(Tool):
    def begin(self):
        hid = [e for e in self.ed.space if is_hidden(e)]
        if hid:
            self.ed.replace(hid, [_hidden_copy(e, False) for e in hid], select_new=False)
            self.ed.message.emit(f"{len(hid)} nesne yeniden gösterildi.")
        else:
            self.ed.message.emit("Gizli nesne yok.")
        self.ed.end_tool()


# ---- benzerini seç ----
def similar_key(e):
    if e.dxftype() == "INSERT":                         # bloklarda ad da aynı olmalı (dinamik kopyalarda asıl ad)
        from .blockname import effective_name
        return (e.dxftype(), e.dxf.get("layer", "0"), effective_name(e))
    return (e.dxftype(), e.dxf.get("layer", "0"))


def similar_to(space, samples, selectable=lambda e: True):
    keys = {similar_key(e) for e in samples}
    return [e for e in space if similar_key(e) in keys and selectable(e) and not is_hidden(e)]


class SelectSimilarTool(ModifyTool):
    NAME = "BENZERİNİ SEÇ"

    def ready(self):
        found = similar_to(self.ed.space, self.sel, self.ed._selectable)
        self.ed.set_selection(found)
        self.ed.message.emit(f"{len(found)} benzer nesne seçildi (aynı tür ve katman).")
        self.ed.end_tool()


# ---- hızlı seç ----
PROPS = ("Tür", "Katman", "Renk", "Çizgi tipi", "Çizgi kalınlığı", "Blok adı", "Yazı içeriği", "Yarıçap", "Uzunluk")
OPS = ("=", "≠", "içerir", ">", "<")


def _length(e):
    t = e.dxftype()
    if t == "LINE":
        return math.dist(xy(e.dxf.start), xy(e.dxf.end))
    if t == "ARC":
        return math.radians((e.dxf.end_angle - e.dxf.start_angle) % 360 or 360) * e.dxf.radius
    if t == "CIRCLE":
        return 2 * math.pi * e.dxf.radius
    if t == "LWPOLYLINE":
        pts = [(x, y) for x, y, *_ in e.get_points("xy")]
        d = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
        return d + (math.dist(pts[-1], pts[0]) if e.closed and len(pts) > 2 else 0)
    return None


def prop_value(e, prop):
    d = e.dxf
    if prop == "Tür":
        return type_name(e.dxftype())
    if prop == "Katman":
        return d.get("layer", "0")
    if prop == "Renk":
        return str(d.get("color", 256)) if d.get("color", 256) != 256 else "DEĞERİ KATMANDAN"
    if prop == "Çizgi tipi":
        return d.get("linetype", "BYLAYER")
    if prop == "Çizgi kalınlığı":
        return str(d.get("lineweight", -1))
    if prop == "Yazı içeriği":
        t = e.dxftype()
        return e.plain_text() if t == "MTEXT" else (d.get("text", "") if t in ("TEXT", "ATTDEF") else None)
    if prop == "Blok adı":
        from .blockname import effective_name
        return effective_name(e) if e.dxftype() == "INSERT" else None
    if prop == "Yarıçap":
        return d.get("radius", None) if e.dxftype() in ("CIRCLE", "ARC") else None
    if prop == "Uzunluk":
        return _length(e)
    return None


def qselect(space, prop, op, value, type_filter=None, selectable=lambda e: True):
    """Koşula uyan nesneler. type_filter: yalnız bu DXF türü (None: hepsi)."""
    out = []
    for e in space:
        if not selectable(e) or is_hidden(e):
            continue
        if type_filter and e.dxftype() != type_filter:
            continue
        v = prop_value(e, prop)
        if v is None:
            if op == "≠" and prop not in ("Blok adı", "Yazı içeriği", "Yarıçap", "Uzunluk"):
                out.append(e)
            continue
        if prop in ("Yarıçap", "Uzunluk"):
            try:
                x = float(str(value).replace(",", "."))
            except ValueError:
                return []
            r = {"=": abs(v - x) < 1e-6, "≠": abs(v - x) >= 1e-6, ">": v > x, "<": v < x, "içerir": False}[op]
        else:
            a, b = str(v).casefold(), str(value).casefold()
            r = {"=": a == b, "≠": a != b, "içerir": b in a, ">": a > b, "<": a < b}[op]
        if r:
            out.append(e)
    return out


def qselect_dialog(parent, ed):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit
    dlg = QDialog(parent)
    dlg.setWindowTitle("Hızlı seç")
    form = QFormLayout(dlg)
    types = sorted({e.dxftype() for e in ed.space})
    ct = QComboBox(); ct.addItem("Tüm türler", None)
    for t in types:
        ct.addItem(type_name(t), t)
    cp = QComboBox(); cp.addItems(PROPS)
    co = QComboBox(); co.addItems(OPS)
    cv = QComboBox(); cv.setEditable(True)
    add = QCheckBox("Mevcut seçime ekle (değilse yerine koy)")

    def fill():
        prop = cp.currentText()
        vals = sorted({str(prop_value(e, prop)) for e in ed.space if prop_value(e, prop) is not None and not is_hidden(e)}, key=str.casefold) \
            if prop not in ("Yazı içeriği", "Yarıçap", "Uzunluk") else []
        cv.clear(); cv.addItems(vals[:500])
    cp.currentIndexChanged.connect(fill); fill()
    form.addRow("Nesne türü", ct); form.addRow("Özellik", cp); form.addRow("İşleç", co); form.addRow("Değer", cv); form.addRow(add)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject)
    form.addRow(bb)
    if dlg.exec():
        found = qselect(ed.space, cp.currentText(), co.currentText(), cv.currentText(), ct.currentData(), ed._selectable)
        if add.isChecked():
            have = {id(e) for e in ed.selection}
            found = list(ed.selection) + [e for e in found if id(e) not in have]
        ed.set_selection(found)
        ed.message.emit(f"{len(found)} nesne seçildi.")


# ---- uzat / kısalt (LENGTHEN) ----
def lengthen_line(e, end_near, delta=None, total=None, percent=None, to_point=None):
    """LINE: tıklanan uca yakın uç hareket eder. Yeni (başlangıç, bitiş) ya da None."""
    a, b = xy(e.dxf.start), xy(e.dxf.end)
    L = math.dist(a, b)
    if L < EPS:
        return None
    fixed, mov = (a, b) if math.dist(end_near, b) <= math.dist(end_near, a) else (b, a)
    ux, uy = (mov[0] - fixed[0]) / L, (mov[1] - fixed[1]) / L
    if to_point is not None:
        newL = max((to_point[0] - fixed[0]) * ux + (to_point[1] - fixed[1]) * uy, 1e-9)
    elif delta is not None:
        newL = L + delta
    elif total is not None:
        newL = total
    elif percent is not None:
        newL = L * percent / 100.0
    else:
        return None
    if newL <= EPS:
        return None
    m = (fixed[0] + ux * newL, fixed[1] + uy * newL)
    return (fixed, m) if fixed is a else (m, fixed)


def lengthen_arc(e, end_near, delta=None, total=None, percent=None, to_point=None):
    """ARC: (yeni başlangıç°, yeni bitiş°) ya da None."""
    c, r = xy(e.dxf.center), e.dxf.radius
    s, en = e.dxf.start_angle, e.dxf.end_angle
    sweep = (en - s) % 360 or 360
    p_end = (c[0] + r * math.cos(math.radians(en)), c[1] + r * math.sin(math.radians(en)))
    p_start = (c[0] + r * math.cos(math.radians(s)), c[1] + r * math.sin(math.radians(s)))
    at_end = math.dist(end_near, p_end) < math.dist(end_near, p_start)
    arc_len = math.radians(sweep) * r
    if to_point is not None:
        ang = math.degrees(math.atan2(to_point[1] - c[1], to_point[0] - c[0]))
        new_sweep = (ang - s) % 360 if at_end else (en - ang) % 360
    else:
        if delta is not None:
            nl = arc_len + delta
        elif total is not None:
            nl = total
        elif percent is not None:
            nl = arc_len * percent / 100.0
        else:
            return None
        new_sweep = math.degrees(nl / r)
    if new_sweep <= 1e-6 or new_sweep >= 360 - 1e-6:
        return None
    return (s, (s + new_sweep) % 360) if at_end else ((en - new_sweep) % 360, en)


def lengthen_pline(e, end_near, delta=None, total=None, percent=None, to_point=None):
    """Açık LWPOLYLINE: tıklanan uçtaki doğrusal parça uzar/kısalır; yeni noktalar listesi ya da None (yaylı parçalar desteklenmez)."""
    if e.closed:
        return None
    pts = [list(p) for p in e.get_points("xyseb")]
    if len(pts) < 2:
        return None
    first = math.dist(end_near, (pts[0][0], pts[0][1])) < math.dist(end_near, (pts[-1][0], pts[-1][1]))
    i, j = (0, 1) if first else (len(pts) - 1, len(pts) - 2)
    seg_bulge = pts[0][4] if first else pts[-2][4]
    if abs(seg_bulge) > 1e-12:
        return None
    a, b = (pts[j][0], pts[j][1]), (pts[i][0], pts[i][1])
    r = lengthen_line(Line.new(dxfattribs={"start": Vec3(a[0], a[1], 0), "end": Vec3(b[0], b[1], 0)}), b, delta, total, percent, to_point)
    if r is None:
        return None
    pts[i][0], pts[i][1] = r[1]
    return [tuple(p) for p in pts]


class LengthenTool(Tool):
    """LENGTHEN: önce seçenek (D delta, P yüzde, T toplam, DY dinamik) ve değer, sonra nesnenin değişecek ucuna yakın tıklanır."""
    selecting = False

    def __init__(self, ed):
        super().__init__(ed)
        self.mode, self.value, self.dyn = None, None, None

    def prompt(self):
        if self.mode is None:
            return "UZAT/KISALT  Seçenek [D]elta / [P]ercent / [T]otal / [DY]namic (nesneye tıklarsanız uzunluğu görürsünüz):"
        if self.mode == "dy":
            return "UZAT/KISALT  Yeni uç noktası:" if self.dyn else "UZAT/KISALT (dinamik)  Nesneyi değişecek ucuna yakın tıklayın:"
        if self.value is None:
            return {"d": "Artış (negatif: kısalt):", "p": "Yüzde (100 = aynı; 150 = %50 uzar):", "t": "Toplam uzunluk:"}[self.mode].join(("UZAT/KISALT  ", ""))
        return f"UZAT/KISALT ({self.mode.upper()}={self.value:g})  Nesneyi değişecek ucuna yakın tıklayın (Enter: bitir):"

    def on_text(self, text):
        t = text.strip().lower().replace("ı", "i")
        if self.mode is None or self.value is None and self.mode != "dy":
            if t in ("d", "delta", "p", "percent", "yuzde", "t", "total", "toplam", "dy", "dynamic", "dinamik"):
                self.mode = {"delta": "d", "percent": "p", "yuzde": "p", "total": "t", "toplam": "t", "dynamic": "dy", "dinamik": "dy"}.get(t, t)
                self.value = None
                self.ed.toolChanged.emit()
                return
        if self.mode in ("d", "p", "t") and self.value is None:
            try:
                v = float(t.replace(",", "."))
            except ValueError:
                self.ed.message.emit(f"Anlaşılmadı: {text}")
                return
            if self.mode in ("p", "t") and v <= 0:
                self.ed.message.emit("Değer sıfırdan büyük olmalı.")
                return
            self.value = v
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def on_point(self, p):
        ed = self.ed
        if self.mode is None:                                # seçenek seçilmeden tıklama: uzunluğu bildir
            e = ed.pick(p, 8.0 / max(ed.scale, 1e-12))
            L = _length(e) if e is not None else None
            ed.message.emit(f"Uzunluk: {L:g}" if L is not None else "Uzunluk hesaplanamadı.")
            return
        if self.mode == "dy" and self.dyn:
            e, near = self.dyn
            self._apply(e, near, to_point=p)
            self.dyn = None
            ed.toolChanged.emit()
            return
        if self.mode != "dy" and self.value is None:
            return
        e = ed.pick(p, 8.0 / max(ed.scale, 1e-12))
        if e is None or e.dxftype() not in ("LINE", "ARC", "LWPOLYLINE"):
            ed.message.emit("Çizgi, yay ya da açık polilin seçin.")
            return
        if self.mode == "dy":
            self.dyn = (e, p)
            ed.set_selection([e])
            ed.toolChanged.emit()
            return
        kw = {"d": {"delta": self.value}, "p": {"percent": self.value}, "t": {"total": self.value}}[self.mode]
        self._apply(e, p, **kw)

    def _apply(self, e, near, **kw):
        ed, t = self.ed, e.dxftype()
        if t == "LINE":
            r = lengthen_line(e, near, **kw)
            n = None if r is None else _line_like(e, r[0], r[1])
        elif t == "ARC":
            r = lengthen_arc(e, near, **kw)
            n = None
            if r is not None:
                n = e.copy(); n.dxf.start_angle, n.dxf.end_angle = r
        else:
            r = lengthen_pline(e, near, **kw)
            n = None
            if r is not None:
                n = e.copy(); n.set_points(r, format="xyseb")
        if n is None:
            ed.message.emit("Bu nesne bu değerle değiştirilemedi.")
            return
        ed.replace([e], [n], select_new=False)

    def on_enter(self):
        self.ed.end_tool()


def _line_like(e, a, b):
    n = e.copy()
    n.dxf.start, n.dxf.end = Vec3(a[0], a[1], e.dxf.start.z), Vec3(b[0], b[1], e.dxf.end.z)
    return n


# ---- çakışanları sil (OVERKILL) ----
def _same_props(a, b):
    g = lambda e: (e.dxf.get("layer", "0"), e.dxf.get("color", 256), e.dxf.get("linetype", "BYLAYER"), e.dxf.get("lineweight", -1))
    return g(a) == g(b)


def overkill(entities, tol=1e-6):
    """(silinecekler, eklenecekler): aynı özellikli çakışan ya da üst üste binen eş doğrusal doğrular birleşir; kopya yay/daire/nokta/polilin silinir.

    Aynı özellik = katman, renk, çizgi tipi, kalınlık. Yalnız uçları değen doğrular birleştirilmez (AutoCAD'deki varsayılanla aynı: örtüşenler birleşir)."""
    olds, news = [], []
    seen = {}
    lines = []
    for e in entities:
        t = e.dxftype()
        key = None
        if t == "CIRCLE":
            c = xy(e.dxf.center); key = ("C", round(c[0] / tol), round(c[1] / tol), round(e.dxf.radius / tol))
        elif t == "ARC":
            c = xy(e.dxf.center); key = ("A", round(c[0] / tol), round(c[1] / tol), round(e.dxf.radius / tol),
                                         round((e.dxf.start_angle % 360) / 1e-5), round((e.dxf.end_angle % 360) / 1e-5))
        elif t == "POINT":
            p = xy(e.dxf.location); key = ("P", round(p[0] / tol), round(p[1] / tol))
        elif t == "LWPOLYLINE":
            pts = tuple((round(x / tol), round(y / tol), round(b / 1e-9)) for x, y, _s, _e, b in e.get_points("xyseb"))
            key = ("PL", bool(e.closed), min(pts, pts[::-1]) if not e.closed and all(p[2] == 0 for p in pts) else pts)
        elif t == "LINE":
            lines.append(e)
            continue
        if key is None:
            continue
        for other in seen.get(key, []):
            if _same_props(e, other):
                olds.append(e)
                break
        else:
            seen.setdefault(key, []).append(e)
    # doğrular: zero-length sil, eş doğrusal örtüşenleri birleştir
    groups = []
    for e in lines:
        a, b = xy(e.dxf.start), xy(e.dxf.end)
        if math.dist(a, b) <= tol:
            olds.append(e)
            continue
        ux, uy = (b[0] - a[0]), (b[1] - a[1])
        L = math.hypot(ux, uy); ux, uy = ux / L, uy / L
        if ux < -1e-12 or (abs(ux) <= 1e-12 and uy < 0):
            ux, uy = -ux, -uy                                 # yön normalize
        off = a[0] * (-uy) + a[1] * ux                        # doğrunun orijine uzaklığı (işaretli)
        for g in groups:
            if _same_props(g["proto"], e) and abs(g["u"][0] - ux) < 1e-9 and abs(g["u"][1] - uy) < 1e-9 and abs(g["off"] - off) < max(tol, 1e-7):
                g["items"].append(e)
                break
        else:
            groups.append({"proto": e, "u": (ux, uy), "off": off, "items": [e]})
    for g in groups:
        ux, uy = g["u"]
        its = []
        for e in g["items"]:
            a, b = xy(e.dxf.start), xy(e.dxf.end)
            ta, tb = a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy
            its.append((min(ta, tb), max(ta, tb), e))
        its.sort(key=lambda t: t[0])
        cur = None
        merged = []
        for lo, hi, e in its:
            if cur and lo < cur[1] - 1e-9:                      # gerçek örtüşme (yalnız uç uca değme birleştirilmez)
                cur[1] = max(cur[1], hi); cur[2].append(e)
                continue
            if cur:
                merged.append(cur)
            cur = [lo, hi, [e]]
        if cur:
            merged.append(cur)
        o0x, o0y = (-uy * g["off"], ux * g["off"])
        for lo, hi, es in merged:
            if len(es) == 1:
                continue
            olds.extend(es)
            a = (o0x + ux * lo, o0y + uy * lo); b = (o0x + ux * hi, o0y + uy * hi)
            n = es[0].copy()
            n.dxf.start, n.dxf.end = Vec3(a[0], a[1], 0), Vec3(b[0], b[1], 0)
            news.append(n)
    return olds, news


class OverkillTool(ModifyTool):
    NAME = "ÇAKIŞANLARI SİL (OVERKILL)"

    def ready(self):
        olds, news = overkill([e for e in self.sel if e.is_alive])
        if not olds:
            self.ed.message.emit("Çakışan ya da yinelenen nesne bulunamadı.")
        else:
            self.ed.replace(olds, news, select_new=False)
            self.ed.message.emit(f"{len(olds)} nesne silindi/birleştirildi, {len(news)} nesne oluşturuldu.")
        self.ed.end_tool()


tools.TOOLS.update({"hide": HideTool, "isolate": IsolateTool, "unisolate": UnisolateTool, "selsimilar": SelectSimilarTool,
                    "lengthen": LengthenTool, "overkill": OverkillTool})
