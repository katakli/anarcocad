"""Düzen (paper space) pencereleri: PENCERE (MVIEW) ile ekleme, PENOLCEK (VPSCALE) ile ölçek değiştirme."""
import math

from ezdxf import bbox as ezbbox
from ezdxf.entities import Viewport
from ezdxf.math import Vec3

from . import props, tools
from .tools import Tool


def model_box(ed):
    """Pencerenin göstereceği model alanı: düzene geçerken model görünümünden alınır, yoksa çizim sınırları."""
    if getattr(ed, "model_box", None):
        return ed.model_box
    ext = ezbbox.extents(ed.cad.msp, fast=True)
    if ext.has_data:
        return (ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y)
    return (0.0, 0.0, 100.0, 100.0)


def view_for(box, w, h, scale=None):
    """(model merkezi, view_height): scale = 1 kâğıt mm kaç model birimi (None: alanı sığdır)."""
    x0, y0, x1, y1 = box
    c = ((x0 + x1) / 2, (y0 + y1) / 2)
    if scale:
        return c, h * scale
    mw, mh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    return c, max(mh, mw * h / w)


def new_viewport(ed, rect, scale=None):
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    c, vh = view_for(model_box(ed), w, h, scale)
    ids = [e.dxf.get("id", 0) for e in ed.space if e.dxftype() == "VIEWPORT"]
    attr = props.attribs(ed)
    return Viewport.new(dxfattribs={**attr, "center": Vec3((x0 + x1) / 2, (y0 + y1) / 2, 0), "width": w, "height": h,
                                    "view_center_point": Vec3(c[0], c[1], 0), "view_height": vh, "status": 2,
                                    "id": max(ids + [1]) + 1}, doc=ed.cad.doc)


class ViewportTool(Tool):
    NAME = "PENCERE"

    def __init__(self, ed):
        super().__init__(ed)
        self.rect = None

    def prompt(self):
        if self.rect:
            return "PENCERE  Ölçek: 1 kâğıt mm = N model birimi (sayı yaz, Enter: görünümü sığdır):"
        return "PENCERE  " + ("Karşı köşe:" if self.pts else "Birinci köşe:")

    def on_point(self, p):
        if self.rect:
            return
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        elif abs(p[0] - self.pts[0][0]) > 1e-9 and abs(p[1] - self.pts[0][1]) > 1e-9:
            a = self.pts[0]
            self.rect = (min(a[0], p[0]), min(a[1], p[1]), max(a[0], p[0]), max(a[1], p[1]))
            self.ed.toolChanged.emit()

    def on_number(self, v):
        if self.rect and v > 0:
            self.finish(v)
            return True
        return False

    def on_enter(self):
        if self.rect:
            self.finish(None)
        else:
            self.ed.end_tool()

    def finish(self, scale):
        self.ed.replace([], [new_viewport(self.ed, self.rect, scale)], select_new=False)
        self.ed.end_tool()

    def preview(self, cur):
        if self.rect:
            x0, y0, x1, y1 = self.rect
            return [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
        if self.pts:
            a = self.pts[0]
            return [[a, (cur[0], a[1]), cur, (a[0], cur[1]), a]]
        return []


class ViewportScaleTool(Tool):
    NAME = "PENOLCEK"

    def __init__(self, ed):
        super().__init__(ed)
        self.vp = None

    def begin(self):
        vps = [e for e in self.ed.selection if e.is_alive and e.dxftype() == "VIEWPORT"]
        if vps:
            self.vp = vps
            self.ed.toolChanged.emit()

    def prompt(self):
        if self.vp:
            return "PENOLCEK  Ölçek: 1 kâğıt mm = N model birimi (sayı yaz, Enter: görünümü sığdır):"
        return "PENOLCEK  Pencerenin kenarına tıklayın:"

    def on_point(self, p):
        if self.vp:
            return
        e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
        if e is None or e.dxftype() != "VIEWPORT":
            self.ed.message.emit("Bir pencere seçin.")
            return
        self.vp = [e]
        self.ed.set_selection([e])
        self.ed.toolChanged.emit()

    def on_number(self, v):
        if self.vp and v > 0:
            self.apply(v)
            return True
        return False

    def on_enter(self):
        if self.vp:
            self.apply(None)
        else:
            self.ed.end_tool()

    def apply(self, scale):
        box = model_box(self.ed)
        news = []
        for e in self.vp:
            n = e.copy()
            c, vh = view_for(box, e.dxf.width, e.dxf.height, scale)
            if scale:
                c = (e.dxf.view_center_point.x, e.dxf.view_center_point.y)       # ölçek değişirken ortalanan yer korunur
            n.dxf.view_center_point = Vec3(c[0], c[1], 0)
            n.dxf.view_height = vh
            news.append(n)
        self.ed.replace(self.vp, news)
        self.ed.end_tool()


tools.TOOLS.update({"viewport": ViewportTool, "vpscale": ViewportScaleTool})
