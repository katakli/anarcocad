"""Ölçülendirme: ayarlar, stil, araçlar (lineer/hizalı zincirli, yarıçap, çap, açı)."""
import math

from . import tools
from .tools import Tool

STYLE = "CAD_OLCU"
UNIT_FACTOR = {"mm": 1.0, "cm": 0.1, "m": 0.001}          # kâğıttaki mm -> çizim birimi
INSUNITS = {4: "mm", 5: "cm", 6: "m"}
PAPER_TEXT_MM = 2.5                                        # kâğıtta yazı yüksekliği
PAPER_BASE_GAP_MM = 7.0                                    # kâğıtta taban ölçü çizgileri arası


class DimSettings:
    """Ölçü ayarları. style=None: 'Ayarlarım' (CAD_OLCU + aşağıdaki değerler); aksi halde dosyadaki stil aynen kullanılır."""

    def __init__(self, doc):
        self.style = None
        self.scale = 50
        self.unit = INSUNITS.get(int(doc.header.get("$INSUNITS", 4) or 4), "mm")
        self.dec = 0
        self.lfac = 1.0
        self.tick = True
        self.text_h = self.default_text_h()
        self.base_gap = self.default_base_gap()

    def default_text_h(self):
        return PAPER_TEXT_MM * self.scale * UNIT_FACTOR[self.unit]

    def default_base_gap(self):
        return PAPER_BASE_GAP_MM * self.scale * UNIT_FACTOR[self.unit]


def ensure_style(doc):
    if STYLE not in doc.dimstyles:
        doc.dimstyles.new(STYLE, dxfattribs={
            "dimtxsty": "Standard", "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimzin": 0, "dimdsep": 44,   # 44 = virgül
            "dimlunit": 2, "dimscale": 1, "dimlfac": 1, "dimdec": 0, "dimtxt": 125, "dimasz": 125,
            "dimexe": 100, "dimexo": 50, "dimgap": 40, "dimadec": 1, "dimazin": 2})
    return STYLE


def style_and_override(ed):
    s = ed.dim
    if s.style and s.style in ed.cad.doc.dimstyles:
        return s.style, {}
    ensure_style(ed.cad.doc)
    h = s.text_h
    ov = {"dimscale": 1, "dimtxt": h, "dimasz": h, "dimexe": h * 0.8, "dimexo": h * 0.4, "dimgap": h * 0.3,
          "dimdec": s.dec, "dimlfac": s.lfac, "dimadec": 1}
    if s.tick:
        ov["dimblk"] = "ARCHTICK"
    return STYLE, ov


# ---- geometri ----
def orientation(p1, p2, loc):
    """Lineer ölçü yönü: 0 yatay, 90 dikey (konum noktasının noktalara göre durumundan)."""
    x0, x1, y0, y1 = min(p1[0], p2[0]), max(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[1], p2[1])
    dx = 0 if x0 <= loc[0] <= x1 else min(abs(loc[0] - x0), abs(loc[0] - x1))
    dy = 0 if y0 <= loc[1] <= y1 else min(abs(loc[1] - y0), abs(loc[1] - y1))
    return 0 if dy >= dx else 90


def aligned_distance(p1, p2, loc):
    """Hizalı ölçü çizgisinin p1→p2 doğrusuna işaretli uzaklığı (sol taraf +)."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) or 1.0
    return ((loc[0] - p1[0]) * -dy + (loc[1] - p1[1]) * dx) / L


def linear_lines(p1, p2, loc, angle):
    q1, q2 = ((p1[0], loc[1]), (p2[0], loc[1])) if angle == 0 else ((loc[0], p1[1]), (loc[0], p2[1]))
    return [[p1, q1], [p2, q2], [q1, q2]]


def aligned_lines(p1, p2, d):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) or 1.0
    n = (-dy / L, dx / L)
    q1, q2 = (p1[0] + n[0] * d, p1[1] + n[1] * d), (p2[0] + n[0] * d, p2[1] + n[1] * d)
    return [[p1, q1], [p2, q2], [q1, q2]]


# ---- araçlar ----
class DimTool(Tool):
    NAME = "ÖLÇÜ"
    text_override = "<>"

    def __init__(self, ed):
        super().__init__(ed)
        self.awaiting_text = False

    @property
    def text_input(self):
        return self.awaiting_text

    def on_text(self, text):
        if self.awaiting_text:
            self.text_override = text.strip() or "<>"
            self.awaiting_text = False
            self.ed.message.emit(f"Ölçü metni: {self.text_override}")
            self.ed.toolChanged.emit()
        elif text.strip().upper() == "T":
            self.awaiting_text = True
            self.ed.toolChanged.emit()
        else:
            super().on_text(text)

    def with_text_prompt(self, base):
        return "ÖLÇÜ  Ölçü metni (<> = ölçülen değer):" if self.awaiting_text else base

    def build(self, fn):
        self.ed.create_dim(fn)


class LinearTool(DimTool):
    ALIGNED = False

    def __init__(self, ed):
        super().__init__(ed)
        self.force = None          # 'H' / 'V' yazılarak yön zorlanabilir
        self.chain = None          # zincir: ('lin', açı, taban) / ('ali', mesafe)
        self.prev = None

    def prompt(self):
        name = "HİZALI ÖLÇÜ" if self.ALIGNED else "ÖLÇÜ"
        if self.awaiting_text:
            return self.with_text_prompt("")
        if self.chain:
            return f"{name}  Sonraki ölçü noktası (Enter: bitir):"
        return [f"{name}  Birinci uzantı noktası:", f"{name}  İkinci uzantı noktası:",
                f"{name}  Ölçü çizgisi konumu (T: metin" + ("" if self.ALIGNED else ", H/V: yön") + "):"][len(self.pts)]

    def last(self):
        return self.prev if self.chain else (self.pts[-1] if self.pts else None)

    def on_text(self, text):
        t = text.strip().upper()
        if not self.ALIGNED and len(self.pts) == 2 and t in ("H", "V"):
            self.force = 0 if t == "H" else 90
            self.ed.message.emit("Yön: " + ("yatay" if t == "H" else "dikey"))
            return
        super().on_text(text)

    def _angle(self, p1, p2, loc):
        return self.force if self.force is not None else orientation(p1, p2, loc)

    def _make(self, p1, p2, loc):
        txt = self.text_override
        if self.ALIGNED:
            d = aligned_distance(p1, p2, loc)
            self.build(lambda m, a, st, ov: m.add_aligned_dim(p1=p1, p2=p2, distance=d, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
            return ("ali", d)
        ang = self._angle(p1, p2, loc)
        self.build(lambda m, a, st, ov: m.add_linear_dim(base=loc, p1=p1, p2=p2, angle=ang, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        return ("lin", ang, loc[1] if ang == 0 else loc[0])

    def on_point(self, p):
        if self.awaiting_text:
            return
        if self.chain:                      # zincir: önceki ikinci nokta → yeni nokta, aynı ölçü çizgisi
            if math.dist(p, self.prev) < 1e-9:
                return
            if self.chain[0] == "ali":
                loc = _aligned_loc(self.prev, p, self.chain[1])
            else:
                loc = (p[0], self.chain[2]) if self.chain[1] == 0 else (self.chain[2], p[1])
            self._make(self.prev, p, loc)
            self.prev = p
            return
        if len(self.pts) < 2:
            if not self.pts or math.dist(p, self.pts[-1]) > 1e-9:
                self.pts.append(p)
                self.ed.toolChanged.emit()
            return
        self.chain = self._make(self.pts[0], self.pts[1], p)
        self.prev = self.pts[1]
        self.ed.toolChanged.emit()

    def preview(self, cur):
        if self.chain:
            if self.chain[0] == "ali":
                return aligned_lines(self.prev, cur, self.chain[1])
            loc = (cur[0], self.chain[2]) if self.chain[1] == 0 else (self.chain[2], cur[1])
            return linear_lines(self.prev, cur, loc, self.chain[1])
        if len(self.pts) == 1:
            return [[self.pts[0], cur]]
        if len(self.pts) == 2:
            if self.ALIGNED:
                return aligned_lines(self.pts[0], self.pts[1], aligned_distance(self.pts[0], self.pts[1], cur))
            return linear_lines(self.pts[0], self.pts[1], cur, self._angle(self.pts[0], self.pts[1], cur))
        return []


def _aligned_loc(p1, p2, d):
    """Hizalı ölçü çizgisi üzerinde bir nokta (zincir için)."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) or 1.0
    return (p1[0] - dy / L * d, p1[1] + dx / L * d)


class BaselineTool(DimTool):
    """Taban çizgili ölçü: önceki lineer/hizalı ölçünün ilk uzantı noktasından başlar,
    her yeni nokta bir öncekinin dışına (ölçü aralığı kadar) yeni bir ölçü çizgisi ekler."""
    NAME = "TABAN ÖLÇÜ"

    def __init__(self, ed):
        super().__init__(ed)
        self.base = None            # (p1, aligned, açı, işaretli uzaklık, sonraki ölçü çizgisi için yön işareti)
        self.off = 0.0

    def begin(self):
        e = self.ed.last_dim_entity()
        if e is not None and not self._load(e):
            e = None
        if e is None:
            self.ed.message.emit("Taban ölçü için önce bir lineer ya da hizalı ölçü çizin (ya da S yazıp birini seçin).")

    def _load(self, e):
        from .grips import _aligned
        d = e.dxf
        if e.dxftype() != "DIMENSION" or d.dimtype & 7 not in (0, 1):
            return False
        p1, p2, base = ((d.defpoint2.x, d.defpoint2.y), (d.defpoint3.x, d.defpoint3.y), (d.defpoint.x, d.defpoint.y))
        al = _aligned(d)
        a = math.atan2(p2[1] - p1[1], p2[0] - p1[0]) if al else math.radians(d.angle)
        nx, ny = -math.sin(a), math.cos(a)
        off = (base[0] - p1[0]) * nx + (base[1] - p1[1]) * ny
        self.base, self.off = (p1, al, a), off
        self.sel = e
        self.ed.toolChanged.emit()
        return True

    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        if self.base is None:
            return "TABAN ÖLÇÜ  Taban ölçüyü seçin (lineer/hizalı ölçüye tıklayın):"
        return "TABAN ÖLÇÜ  Sonraki ölçü noktası (T: metin, S: taban seç, Enter: bitir):"

    def last(self):
        return self.base[0] if self.base else None

    def on_text(self, text):
        if text.strip().upper() == "S":
            self.base = None
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def _next_off(self):
        return self.off + (self.ed.dim.base_gap if self.off >= 0 else -self.ed.dim.base_gap)

    def on_point(self, p):
        if self.awaiting_text:
            return
        ed = self.ed
        if self.base is None:
            tol = 10.0 / max(ed.scale, 1e-12)
            e = ed.pick(p, tol) or ed.pick(getattr(ed, "raw", p), tol)
            if e is None or not self._load(e):
                ed.message.emit("Lineer ya da hizalı bir ölçü seçin.")
            return
        p1, aligned, a = self.base
        if math.dist(p, p1) < 1e-9:
            return
        off, txt = self._next_off(), self.text_override
        if aligned:
            a = math.atan2(p[1] - p1[1], p[0] - p1[0])
            ed.create_dim(lambda m, at, st, ov: m.add_aligned_dim(p1=p1, p2=p, distance=off, text=txt, dimstyle=st, override=dict(ov), dxfattribs=at))
        else:
            nx, ny = -math.sin(a), math.cos(a)
            loc = (p1[0] + nx * off, p1[1] + ny * off)
            ang = math.degrees(a)
            ed.create_dim(lambda m, at, st, ov: m.add_linear_dim(base=loc, p1=p1, p2=p, angle=ang, text=txt, dimstyle=st, override=dict(ov), dxfattribs=at))
        self.off = off

    def preview(self, cur):
        if self.base is None:
            return []
        p1, aligned, a = self.base
        off = self._next_off()
        if aligned:
            return aligned_lines(p1, cur, off)
        nx, ny = -math.sin(a), math.cos(a)
        k = (cur[0] - p1[0]) * nx + (cur[1] - p1[1]) * ny
        q1 = (p1[0] + nx * off, p1[1] + ny * off)
        q2 = (cur[0] + nx * (off - k), cur[1] + ny * (off - k))
        return [[p1, q1], [cur, q2], [q1, q2]]


class AlignedTool(LinearTool):
    ALIGNED = True


def _pick_round(ed, pt, tol):
    """İmlecin altındaki en yakın daire/yay (ölçü gibi diğer nesneler atlanır)."""
    ed.ensure_index()
    best, bd = None, tol
    for e, g in ed.index.query((pt[0] - tol, pt[1] - tol, pt[0] + tol, pt[1] + tol)):
        if e.dxftype() in ("CIRCLE", "ARC") and ed._selectable(e) and g.distance(pt) <= bd:
            best, bd = e, g.distance(pt)
    return best


class RadialTool(DimTool):
    DIAMETER = False

    def __init__(self, ed):
        super().__init__(ed)
        self.target = None

    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        name = "ÇAP ÖLÇÜSÜ" if self.DIAMETER else "YARIÇAP ÖLÇÜSÜ"
        return f"{name}  Daire ya da yay seçin:" if self.target is None else f"{name}  Ölçü çizgisi konumu (T: metin):"

    def on_point(self, p):
        if self.awaiting_text:
            return
        ed = self.ed
        if self.target is None:
            tol = 10.0 / max(ed.scale, 1e-12)
            e = _pick_round(ed, p, tol) or _pick_round(ed, getattr(ed, "raw", p), tol)
            if e is None:
                ed.message.emit("Daire ya da yay seçin.")
                return
            self.target = e
            ed.set_selection([e])
            ed.toolChanged.emit()
            return
        c, r = self.target.dxf.center, self.target.dxf.radius
        center = (c.x, c.y)
        ang = math.degrees(math.atan2(p[1] - center[1], p[0] - center[0]))
        loc = p if math.dist(p, center) > r else None
        txt, diam = self.text_override, self.DIAMETER
        if diam:
            ed.create_dim(lambda m, a, st, ov: m.add_diameter_dim(center=center, radius=r, angle=ang, location=loc, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        else:
            ed.create_dim(lambda m, a, st, ov: m.add_radius_dim(center=center, radius=r, angle=ang, location=loc, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        ed.clear_selection()
        ed.end_tool()

    def preview(self, cur):
        if self.target is None:
            return []
        c = self.target.dxf.center
        return [[(c.x, c.y), cur]]


class DiameterTool(RadialTool):
    DIAMETER = True


class AngularTool(DimTool):
    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        return ["AÇI ÖLÇÜSÜ  Köşe (tepe) noktası:", "AÇI ÖLÇÜSÜ  Birinci kol üzerinde nokta:",
                "AÇI ÖLÇÜSÜ  İkinci kol üzerinde nokta:", "AÇI ÖLÇÜSÜ  Yay konumu (T: metin):"][len(self.pts)]

    def on_point(self, p):
        if self.awaiting_text:
            return
        if len(self.pts) < 3:
            if not self.pts or math.dist(p, self.pts[-1]) > 1e-9:
                self.pts.append(p)
                self.ed.toolChanged.emit()
            return
        c, p1, p2 = self.pts
        a1, a2 = math.atan2(p1[1] - c[1], p1[0] - c[0]), math.atan2(p2[1] - c[1], p2[0] - c[0])
        al = math.atan2(p[1] - c[1], p[0] - c[0])
        span = (a2 - a1) % (2 * math.pi)
        if (al - a1) % (2 * math.pi) > span:       # konum, saat yönünün tersine p1→p2 yayının dışında: öbür yayı ölç
            p1, p2 = p2, p1
        txt = self.text_override
        self.ed.create_dim(lambda m, a, st, ov: m.add_angular_dim_3p(base=p, center=c, p1=p1, p2=p2, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        self.ed.end_tool()

    def preview(self, cur):
        if not self.pts:
            return []
        out = [[self.pts[0], q] for q in self.pts[1:]]
        c = self.pts[0]
        if len(self.pts) == 3:
            r = math.dist(c, cur)
            a1, a2 = (math.atan2(q[1] - c[1], q[0] - c[0]) for q in self.pts[1:3])
            al = math.atan2(cur[1] - c[1], cur[0] - c[0])
            if (al - a1) % (2 * math.pi) > (a2 - a1) % (2 * math.pi):
                a1, a2 = a2, a1
            sweep = (a2 - a1) % (2 * math.pi)
            out.append([(c[0] + r * math.cos(a1 + sweep * i / 48), c[1] + r * math.sin(a1 + sweep * i / 48)) for i in range(49)])
        else:
            out.append([self.pts[-1], cur])
        return out


tools.TOOLS.update({"dim": LinearTool, "dimaligned": AlignedTool, "dimradius": RadialTool,
                    "dimdiameter": DiameterTool, "dimangular": AngularTool, "dimbaseline": BaselineTool})
