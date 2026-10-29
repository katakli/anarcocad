"""Eğri ve açıklama araçları: spline (uyum noktalarından) ve leader (ok çizgisi + yazı)."""
from ezdxf.entities import Leader, MText, Spline
from ezdxf.math import Vec3, fit_points_to_cubic_bezier

from . import dimension, props, texttool, tools
from .tools import Tool


def curve_pts(pts, close=False, n=24):
    """Uyum noktalarından geçen eğriyi çizgi parçalarına açar (önizleme için)."""
    pts = list(pts) + ([pts[0]] if close and len(pts) > 2 else [])
    if len(pts) < 3:
        return pts
    bs = fit_points_to_cubic_bezier([Vec3(x, y, 0) for x, y in pts])
    return [(v.x, v.y) for v in bs.approximate(n * (len(pts) - 1))]


class SplineTool(Tool):
    NAME = "SPLİNE"

    def prompt(self):
        if not self.pts:
            return "SPLİNE  İlk nokta:"
        return "SPLİNE  Sonraki nokta (C: kapat, Enter: bitir):"

    def on_point(self, p):
        if not self.pts or p != self.pts[-1]:
            self.pts.append(p)
        self.ed.toolChanged.emit()

    def on_text(self, text):
        if text.strip().upper() == "C" and len(self.pts) >= 3:
            self.finish(close=True)
        else:
            super().on_text(text)

    def on_enter(self):
        self.finish()

    def finish(self, close=False):
        if len(self.pts) >= 2:
            pts = list(self.pts) + ([self.pts[0]] if close else [])
            e = Spline.new(dxfattribs=props.attribs(self.ed), doc=self.ed.cad.doc)
            e.fit_points = [Vec3(x, y, 0) for x, y in pts]
            if close:
                e.closed = True
            self.ed.replace([], [e], select_new=False)
        self.ed.end_tool()

    def preview(self, cur):
        return [curve_pts(self.pts + [cur])] if self.pts else []


class LeaderTool(Tool):
    """Ok ucundan başlayıp noktalar eklenir; Enter'dan sonra yazı sorulur (boş bırakılırsa yalnız ok çizgisi)."""
    NAME = "LEADER"

    def __init__(self, ed):
        super().__init__(ed)
        self.typing = False

    @property
    def text_input(self):
        return self.typing

    def prompt(self):
        if self.typing:
            return "LEADER  Yazıyı yazın (Enter: bitir, boş: yalnız ok):"
        if not self.pts:
            return "LEADER  Ok ucu:"
        return "LEADER  Sonraki nokta (Enter: yazıya geç):"

    def on_point(self, p):
        if self.typing:
            return
        if not self.pts or p != self.pts[-1]:
            self.pts.append(p)
        self.ed.toolChanged.emit()

    def on_text(self, text):
        if self.typing:
            self.finish(text.strip())
        else:
            super().on_text(text)

    def on_enter(self):
        if self.typing:
            self.finish("")
        elif len(self.pts) >= 2:
            self.typing = True
            self.ed.toolChanged.emit()
        else:
            self.ed.end_tool()

    def finish(self, text):
        ed = self.ed
        doc = ed.cad.doc
        dimension.ensure_style(doc)
        style, _ov = dimension.style_and_override(ed)
        attr = props.attribs(ed)
        lead = Leader.new(dxfattribs={**attr, "dimstyle": style, "has_arrowhead": 1, "path_type": 0, "annotation_type": 3}, doc=doc)
        lead.set_vertices([Vec3(x, y, 0) for x, y in self.pts])
        news = [lead]
        if text:
            st = ed.text
            texttool.ensure_style(doc, st.style)
            a, b = self.pts[-2], self.pts[-1]
            h = texttool.style_height(doc, st.style) or st.height
            left = b[0] >= a[0]
            m = MText.new(dxfattribs={**attr, "style": st.style, "char_height": h, "width": 0.0,
                                      "attachment_point": 4 if left else 6,
                                      "insert": Vec3(b[0] + (h * 0.5 if left else -h * 0.5), b[1], 0)}, doc=doc)
            m.text = text
            news.append(m)
        ed.replace([], news, select_new=False)
        ed.end_tool()

    def preview(self, cur):
        return [self.pts + [cur]] if self.pts and not self.typing else ([self.pts] if self.pts else [])


tools.TOOLS.update({"spline": SplineTool, "leader": LeaderTool})
