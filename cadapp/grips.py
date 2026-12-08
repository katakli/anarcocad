"""Tutamaçlar (grip): seçili nesnelerin uç/orta/merkez noktaları; tutamağı sürükleyerek nesneyi düzenler."""
import math

from ezdxf.math import Matrix44, Vec3

from .geometry import compute_geo
from .tools import Tool, arc_from3

MAX_GRIP_ENTITIES = 100      # bundan fazla nesne seçiliyse tutamaç gösterilmez (AutoCAD gibi)


class Grip:
    __slots__ = ("e", "kind", "idx", "pt")

    def __init__(self, e, kind, idx, pt):
        self.e, self.kind, self.idx, self.pt = e, kind, idx, pt


def _xy(v):
    return (v.x, v.y)


def _arc_pts(e):
    d = e.dxf
    c, r = _xy(d.center), d.radius
    a0, a1 = math.radians(d.start_angle), math.radians(d.end_angle)
    sweep = (a1 - a0) % (2 * math.pi) or 2 * math.pi
    at = lambda a: (c[0] + r * math.cos(a), c[1] + r * math.sin(a))
    return c, at(a0), at(a0 + sweep / 2), at(a1)       # merkez, başlangıç, orta, bitiş


def grips_for(e):
    t, d, out = e.dxftype(), e.dxf, []
    try:
        if t == "LINE":
            a, b = _xy(d.start), _xy(d.end)
            out = [Grip(e, "end", 0, a), Grip(e, "end", 1, b), Grip(e, "move", 0, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))]
        elif t == "LWPOLYLINE":
            pts = [(x, y, bulge) for x, y, _s, _e, bulge in e.get_points("xyseb")]
            n = len(pts)
            out = [Grip(e, "vertex", i, (x, y)) for i, (x, y, _b) in enumerate(pts)]
            for i in range(n if e.closed else n - 1):
                a, b = pts[i], pts[(i + 1) % n]
                if not a[2]:                              # yaylı segmentlerin orta tutamağı yok
                    out.append(Grip(e, "seg", i, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)))
        elif t == "CIRCLE":
            c, r = _xy(d.center), d.radius
            out = [Grip(e, "move", 0, c)] + [Grip(e, "radius", k, (c[0] + r * math.cos(k * math.pi / 2), c[1] + r * math.sin(k * math.pi / 2))) for k in range(4)]
        elif t == "ARC":
            c, s, m, en = _arc_pts(e)
            out = [Grip(e, "move", 0, c), Grip(e, "arc_pt", 0, s), Grip(e, "arc_pt", 1, en), Grip(e, "arc_pt", 2, m)]
        elif t in ("TEXT", "MTEXT", "INSERT"):
            out = [Grip(e, "move", 0, _xy(d.insert))]
        elif t == "POINT":
            out = [Grip(e, "move", 0, _xy(d.location))]
        elif t == "VIEWPORT" and d.get("id", 0) != 1:
            c, w, h = _xy(d.center), d.width, d.height
            out = [Grip(e, "move", 0, c)] + [Grip(e, "vp_corner", i, (c[0] + sx * w / 2, c[1] + sy * h / 2))
                                              for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1)))]
        elif t in ("XLINE", "RAY"):
            out = [Grip(e, "move", 0, _xy(d.start))]
        elif t == "DIMENSION":
            kind = d.dimtype & 7
            if kind in (0, 1):                            # lineer / hizalı
                out = [Grip(e, "dim_ext", 0, _xy(d.defpoint2)), Grip(e, "dim_ext", 1, _xy(d.defpoint3)),
                       Grip(e, "dim_line", 0, _xy(d.defpoint))]
            out.append(Grip(e, "dim_text", 0, _xy(d.text_midpoint)))
    except Exception:
        out = []
    return out


def _aligned(d):
    """Hizalı ölçü: dimtype 1 ya da (ezdxf gibi) eksene paralel olmayan açılı lineer ölçü; uzantı noktalarını izler."""
    return d.dimtype & 7 == 1 or (d.dimtype & 7 == 0 and abs(math.sin(2 * math.radians(d.get("angle", 0.0)))) > 1e-6)


def _dim_dir(d):
    """Ölçü çizgisinin birim yönü (lineer: açı, hizalı: uzantı noktaları arası)."""
    if _aligned(d):
        a, b = _xy(d.defpoint2), _xy(d.defpoint3)
        L = math.dist(a, b) or 1.0
        return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
    ang = math.radians(d.angle)
    return (math.cos(ang), math.sin(ang))


def _dim_moved(g, p):
    """Ölçü tutamağı p'ye taşınınca yeni uzantı noktaları / ölçü çizgisi noktası: (defpoint2, defpoint3, defpoint)."""
    d = g.e.dxf
    p2, p3, base = _xy(d.defpoint2), _xy(d.defpoint3), _xy(d.defpoint)
    if g.kind == "dim_ext":
        if g.idx == 0:
            p2 = p
        else:
            p3 = p
        if _aligned(d):                                   # hizalı: ölçü çizgisi kendi uzaklığını korur
            dx, dy = _dim_dir(d)
            off = (base[0] - _xy(d.defpoint3)[0]) * -dy + (base[1] - _xy(d.defpoint3)[1]) * dx
            nx, ny = _dim_dir_pts(p2, p3)
            base = (p3[0] - ny * off, p3[1] + nx * off)
    elif g.kind == "dim_line":
        dx, dy = _dim_dir(d)
        k = (p[0] - base[0]) * -dy + (p[1] - base[1]) * dx          # dik doğrultuda kayma
        base = (base[0] - dy * k, base[1] + dx * k)
    return p2, p3, base


def _dim_dir_pts(a, b):
    L = math.dist(a, b) or 1.0
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


def apply_dim_grip(g, p):
    from ezdxf.entities.dimstyleoverride import DimStyleOverride
    n, d_ = g.e.copy(), g.e.dxf
    o = DimStyleOverride(n)
    if g.kind == "dim_text":
        o.user_location_override(Vec3(p[0], p[1], 0))
    else:
        p2, p3, base = _dim_moved(g, p)
        if math.dist(p2, p3) < 1e-9:
            return None
        n.dxf.defpoint2, n.dxf.defpoint3, n.dxf.defpoint = Vec3(p2[0], p2[1], 0), Vec3(p3[0], p3[1], 0), Vec3(base[0], base[1], 0)
        if _aligned(d_):                                  # hizalı ölçü: ölçüm yönü uzantı noktalarını izler
            n.dxf.angle = math.degrees(math.atan2(p3[1] - p2[1], p3[0] - p2[0]))
    o.render()
    n.virtual_block_content = None                        # kopyadan gelen eski geometri, yenisinin üstüne yazılmasın
    from .dimbreak import reapply
    reapply(n, g.e)
    if g.kind == "dim_ext":                               # elle sürüklenen uzantı noktası nesneden kopar
        from . import assoc
        assoc.drop_slot(n, "p2" if g.idx == 0 else "p3")
    return n


def dim_preview(g, p):
    """Sürüklerken hafif önizleme çizgileri (gerçek ölçü bırakınca yeniden çizilir)."""
    if g.kind == "dim_text":
        return []
    p2, p3, base = _dim_moved(g, p)
    ux, uy = _dim_dir_pts(p2, p3) if _aligned(g.e.dxf) else _dim_dir(g.e.dxf)
    k2, k3 = ((base[0] - q[0]) * -uy + (base[1] - q[1]) * ux for q in (p2, p3))
    q2, q3 = (p2[0] - uy * k2, p2[1] + ux * k2), (p3[0] - uy * k3, p3[1] + ux * k3)
    return [[p2, q2], [p3, q3], [q2, q3]]


def apply_grip(g, p):
    """Tutamak p noktasına sürüklenince nesnenin yeni (kopya) hali; geçersizse None."""
    if g.kind.startswith("dim_"):
        try:
            return apply_dim_grip(g, p)
        except Exception:
            return None
    e, d = g.e, g.e.dxf
    n = e.copy()
    if g.kind == "move":
        n.transform(Matrix44.translate(p[0] - g.pt[0], p[1] - g.pt[1], 0))
    elif g.kind == "vp_corner":                # pencere köşesi: karşı köşe sabit, ölçek (kâğıt/model) korunur
        sx, sy = ((-1, -1), (1, -1), (1, 1), (-1, 1))[g.idx]
        c, w, h = d.center, d.width, d.height
        ox, oy = c.x - sx * w / 2, c.y - sy * h / 2
        nw, nh = abs(p[0] - ox), abs(p[1] - oy)
        if nw < 1e-6 or nh < 1e-6:
            return None
        k = h / d.view_height
        n.dxf.center = Vec3((p[0] + ox) / 2, (p[1] + oy) / 2, 0)
        n.dxf.width, n.dxf.height = nw, nh
        n.dxf.view_height = nh / k
    elif g.kind == "end":
        v = Vec3(p[0], p[1], 0)
        if g.idx == 0:
            n.dxf.start = v
        else:
            n.dxf.end = v
    elif g.kind in ("vertex", "seg"):
        pts = [list(q) for q in e.get_points("xyseb")]
        if g.kind == "vertex":
            pts[g.idx][0], pts[g.idx][1] = p[0], p[1]
        else:
            dx, dy = p[0] - g.pt[0], p[1] - g.pt[1]
            for i in (g.idx, (g.idx + 1) % len(pts)):
                pts[i][0] += dx
                pts[i][1] += dy
        n.set_points([tuple(q) for q in pts], format="xyseb")
    elif g.kind == "radius":
        r = math.dist(_xy(d.center), p)
        if r < 1e-9:
            return None
        n.dxf.radius = r
    elif g.kind == "arc_pt":
        c, s, m, en = _arc_pts(e)
        pts = [s, m, en]
        pts[{0: 0, 1: 2, 2: 1}[g.idx]] = p            # idx: 0 başlangıç, 1 bitiş, 2 orta
        arc = arc_from3(*pts)
        if not arc:
            return None
        (cx, cy), r, a0, a1 = arc
        n.dxf.center, n.dxf.radius, n.dxf.start_angle, n.dxf.end_angle = Vec3(cx, cy, 0), r, a0, a1
    else:
        return None
    return n


class GripTool(Tool):
    """Tutamak düzenleme: sıcak tutamak imleci izler; tıklayınca ya da sürükleyip bırakınca uygulanır."""

    def __init__(self, ed, grip):
        super().__init__(ed)
        self.grip = grip
        self.pts = [grip.pt]       # last(): ortho ve @dx,dy bu noktaya göredir

    def prompt(self):
        k = self.grip.kind
        what = {"move": "TAŞI", "radius": "YARIÇAP", "arc_pt": "YAY", "dim_text": "ÖLÇÜ YAZISI", "dim_line": "ÖLÇÜ ÇİZGİSİ",
                "dim_ext": "ÖLÇÜ NOKTASI"}.get(k, "GERDİR")
        return f"{what}  Yeni nokta (Esc: vazgeç):"

    def on_point(self, p):
        n = apply_grip(self.grip, p)
        if n is not None:
            self.ed.replace([self.grip.e], [n])
        self.ed.end_tool()

    def on_number(self, v):
        if self.grip.kind == "radius" and v > 0:
            n = self.grip.e.copy()
            n.dxf.radius = v
            self.ed.replace([self.grip.e], [n])
            self.ed.end_tool()
            return True
        return False

    def on_enter(self):
        self.ed.end_tool()          # Enter/boş: vazgeç

    def preview(self, cur):
        if self.grip.kind.startswith("dim_"):
            return dim_preview(self.grip, cur) + [[self.grip.pt, cur]]
        n = apply_grip(self.grip, cur)
        g = n is not None and compute_geo(n)
        return ([list(l) for l in g.lines] if g else []) + [[self.grip.pt, cur]]
