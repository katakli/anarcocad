"""Sonsuz yardımcı doğrular: XLINE (iki yana sonsuz) ve RAY (tek yana sonsuz).

ezdxf bunları sınırlı bir parça olarak çizdiği için görünümde burada, ekrana kırpılarak çizilir.
Seçme / yakalama için geometry.py bunları çok uzun bir doğru parçası sayar."""
import math

from ezdxf.math import Vec3
from ezdxf.entities import Ray, XLine
from ezdxf.addons.drawing import RenderContext
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPen

from . import props, tools
from .tools import Tool


def clip(a, d, rect, both):
    """a + t·d doğrusunun (t>=0 ya da her t) dikdörtgenle kesişen parçası: ((x0,y0),(x1,y1)) ya da None."""
    x0, y0, x1, y1 = rect
    lo, hi = (-math.inf if both else 0.0), math.inf
    for p, q, lo_b, hi_b in ((a[0], d[0], x0, x1), (a[1], d[1], y0, y1)):
        if abs(q) < 1e-15:
            if not lo_b <= p <= hi_b:
                return None
            continue
        t0, t1 = (lo_b - p) / q, (hi_b - p) / q
        lo, hi = max(lo, min(t0, t1)), min(hi, max(t0, t1))
    if lo > hi:
        return None
    return (a[0] + d[0] * lo, a[1] + d[1] * lo), (a[0] + d[0] * hi, a[1] + d[1] * hi)


def style_of(doc, ctx, e, bg):
    """(renk, kalınlık px, kesikli mi) — katman/blok'a göre çözülmüş."""
    pr = ctx.resolve_all(e)
    col = QColor(pr.color[:7])
    if col.name() in ("#ffffff", "#000000"):                     # ACI 7: zemine karşı zıt renk
        col = QColor(0, 0, 0) if QColor(bg).lightness() > 140 else QColor(255, 255, 255)
    lw = pr.lineweight if pr.lineweight and pr.lineweight > 0 else 0
    pattern = []
    try:
        if pr.linetype_name.upper() not in ("CONTINUOUS", "BYLAYER", "BYBLOCK"):
            pattern = [float(t.value) for t in doc.linetypes.get(pr.linetype_name).pattern_tags.tags if t.code == 49]   # [çizgi+, boşluk-, nokta 0 …]
    except Exception:
        pattern = []
    return col, max(1.0, lw / 25.0), pattern


def draw(view, p, ed):
    """Görünür alana kırpılmış sonsuz doğruları ve seçili olanların vurgusunu çizer."""
    inf = ed.index.infinite
    if not inf:
        return
    doc = view.doc
    cache = view._inf_style
    if cache.get("doc") is not doc:
        cache.clear()
        cache["doc"] = doc
        cache["ctx"] = RenderContext(doc)
    r = view.mapToScene(view.viewport().rect()).boundingRect()
    rect = (r.left(), r.top(), r.right(), r.bottom())
    xf = view.viewportTransform()
    p.setBrush(Qt.NoBrush)
    for k, e in list(inf.items()):
        try:
            layer = doc.layers.get(e.dxf.layer)
            if not layer.is_on() or layer.is_frozen():
                continue
            if k not in cache:
                cache[k] = style_of(doc, cache["ctx"], e, view.bg)
            col, w, pattern = cache[k]
            o, v = e.dxf.start, e.dxf.unit_vector
            seg = clip((o.x, o.y), (v.x, v.y), rect, e.dxftype() == "XLINE")
            if seg is None:
                continue
            a, b = xf.map(QPointF(*seg[0])), xf.map(QPointF(*seg[1]))
            sel = any(s is e for s in ed.selection)
            width = 2.2 if sel else (w if view.lw_display else 1.0)
            pen = QPen(QColor("#4fc3f7") if sel else col, width)
            if pattern and not sel:                  # gerçek desen: LTSCALE × nesne ölçeği, dünya birimi → piksel
                f = doc.header.get("$LTSCALE", 1.0) * (e.dxf.get("ltscale", 1.0) or 1.0) * abs(xf.m11())
                pen.setDashPattern([max(abs(v) * f, 0.5) / width for v in pattern])
            p.setPen(pen)
            p.drawLine(a, b)
        except Exception:
            continue


class XlineTool(Tool):
    NAME = "XLINE"
    KIND = "xline"

    def __init__(self, ed):
        super().__init__(ed)
        self.mode = None            # None: nokta, "H"/"V": yatay/düşey, "A": açı bekleniyor

    def prompt(self):
        if self.mode == "A":
            return f"{self.NAME}  Açı (derece yaz ya da ikinci noktayı tıkla):"
        if not self.pts:
            if self.mode in ("H", "V"):
                return f"{self.NAME}  {'Yatay' if self.mode == 'H' else 'Düşey'}: geçtiği nokta (Enter: bitir):"
            return f"{self.NAME}  Başlangıç noktası (H: yatay, V: düşey, A: açı):"
        return f"{self.NAME}  Geçtiği ikinci nokta (Enter: bitir):"

    @staticmethod
    def unit(a, b):
        d = math.dist(a, b)
        return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 1e-12 else None

    def make(self, a, u):
        doc = self.ed.cad.doc
        cls = XLine if self.KIND == "xline" else Ray
        e = cls.new(dxfattribs={**props.attribs(self.ed), "start": Vec3(a[0], a[1], 0), "unit_vector": Vec3(u[0], u[1], 0)}, doc=doc)
        self.ed.replace([], [e], select_new=False)

    def on_point(self, p):
        if self.mode in ("H", "V"):
            self.make(p, (1.0, 0.0) if self.mode == "H" else (0.0, 1.0))
        elif self.mode == "A" and not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        elif self.mode == "A":
            u = self.unit(self.pts[0], p)
            if u:
                self.make(self.pts[0], u)
        elif not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        else:
            u = self.unit(self.pts[0], p)
            if u:
                self.make(self.pts[0], u)       # aynı başlangıçtan birden fazla doğru çizilebilir

    def on_number(self, v):
        if self.mode == "A" and self.pts:
            a = math.radians(v)
            self.make(self.pts[0], (math.cos(a), math.sin(a)))
            return True
        return False

    def on_text(self, text):
        t = text.strip().upper()
        if not self.pts and t in ("H", "V"):
            self.mode = t
            self.ed.toolChanged.emit()
        elif not self.pts and t == "A":
            self.mode = "A"
            self.ed.toolChanged.emit()
        else:
            super().on_text(text)

    def preview(self, cur):
        if self.mode in ("H", "V"):
            u = (1.0, 0.0) if self.mode == "H" else (0.0, 1.0)
            return [self._long(cur, u)]
        if not self.pts:
            return []
        u = self.unit(self.pts[0], cur)
        return [self._long(self.pts[0], u)] if u else []

    def _long(self, a, u):
        s = self.ed.scale and 1e4 / self.ed.scale or 1e4        # ekranı aşan, ama sınırlı uzunluk
        return [(a[0] - u[0] * s, a[1] - u[1] * s) if self.KIND == "xline" else a, (a[0] + u[0] * s, a[1] + u[1] * s)]


class RayTool(XlineTool):
    NAME = "RAY"
    KIND = "ray"


tools.TOOLS.update({"xline": XlineTool, "ray": RayTool})
