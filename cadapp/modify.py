"""Değiştirme araçları: taşı, kopyala, döndür, ölçekle, aynala, ötele, kırp, uzat, parçala, gerdir, blok."""
import math
import re

from ezdxf.math import Matrix44, Vec3

from . import tools
from .tools import Tool, arc_pts

EPS = 1e-9


# ---- geometri yardımcıları ----
def seg_seg(p, p2, q, q2):
    """İki doğru parçasının kesişimi: (t, u) ya da None (t: p-p2 üzerinde, u: q-q2 üzerinde)."""
    rx, ry, sx, sy = p2[0] - p[0], p2[1] - p[1], q2[0] - q[0], q2[1] - q[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-12:
        return None
    qx, qy = q[0] - p[0], q[1] - p[1]
    t, u = (qx * sy - qy * sx) / den, (qx * ry - qy * rx) / den
    return (t, u) if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS else None


def ray_seg(o, d, q, q2):
    """o noktasından d yönünde çıkan ışının doğru parçasıyla kesişimi: o + d*t için t (>0) ya da None."""
    sx, sy = q2[0] - q[0], q2[1] - q[1]
    den = d[0] * sy - d[1] * sx
    if abs(den) < 1e-12:
        return None
    qx, qy = q[0] - o[0], q[1] - o[1]
    t, u = (qx * sy - qy * sx) / den, (qx * d[1] - qy * d[0]) / den
    return t if t > 1e-7 and -EPS <= u <= 1 + EPS else None


def seg_circle(a, b, c, r):
    dx, dy, fx, fy = b[0] - a[0], b[1] - a[1], a[0] - c[0], a[1] - c[1]
    A, B, C = dx * dx + dy * dy, 2 * (fx * dx + fy * dy), fx * fx + fy * fy - r * r
    if A < 1e-18:
        return []
    disc = B * B - 4 * A * C
    if disc < 0:
        return []
    out = []
    for s in {(-B - math.sqrt(disc)) / (2 * A), (-B + math.sqrt(disc)) / (2 * A)}:
        if -EPS <= s <= 1 + EPS:
            out.append((a[0] + s * dx, a[1] + s * dy))
    return out


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def xy(v):
    return (v.x, v.y)


def mat_fn(m):
    return lambda p: tuple(m.transform(Vec3(p[0], p[1], 0)))[:2]


def mirror_matrix(p1, p2):
    th = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    return Matrix44.chain(Matrix44.translate(-p1[0], -p1[1], 0), Matrix44.z_rotate(-th),
                          Matrix44.scale(1, -1, 1), Matrix44.z_rotate(th), Matrix44.translate(p1[0], p1[1], 0))


def has_bulge(e):
    return e.dxftype() == "LWPOLYLINE" and any(abs(b) > 1e-12 for *_, b in e.get_points("xyseb"))


# ---- tabanlar ----
class ModifyTool(Tool):
    NAME = ""
    needs_selection = True

    def __init__(self, ed):
        super().__init__(ed)
        self.stage, self.sel = 0, []
        if self.needs_selection:
            if ed.selection:
                self.sel, self.stage = list(ed.selection), 1
            else:
                self.selecting = True

    def begin(self):
        if self.stage == 1 or not self.needs_selection:
            self.ready()

    def ready(self):
        """Seçim tamamlandığında bir kez çağrılır."""

    def prompt(self):
        if self.needs_selection and self.stage == 0:
            return f"{self.NAME}  Nesneleri seçin (Enter: tamam):"
        return self.stage_prompt()

    def stage_prompt(self):
        return self.NAME

    def on_enter(self):
        if self.needs_selection and self.stage == 0:
            if not self.ed.selection:
                self.ed.message.emit("Nesne seçilmedi.")
                self.ed.end_tool()
                return
            self.sel, self.stage, self.selecting = list(self.ed.selection), 1, False
            self.ed.toolChanged.emit()
            self.ready()
        else:
            self.ed.end_tool()

    def next(self):
        self.stage += 1
        self.ed.toolChanged.emit()

    def sel_lines(self):
        out = []
        for e in self.sel:
            g = self.ed.index.geo.get(id(e))
            if g:
                out += g[1].lines
        return out

    def preview_with(self, fn):
        return [[fn(p) for p in pts] for pts in self.sel_lines()]


class MoveTool(ModifyTool):
    NAME = "TAŞI"

    def stage_prompt(self):
        return "TAŞI  Başlangıç (referans) noktası:" if self.stage == 1 else "TAŞI  Hedef nokta:"

    def matrix(self, p):
        return Matrix44.translate(p[0] - self.pts[0][0], p[1] - self.pts[0][1], 0)

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()
        elif self.stage == 2:
            m = self.matrix(p)
            self.ed.replace(self.sel, [self.ed.transformed(e, m) for e in self.sel])
            self.ed.end_tool()

    def preview(self, cur):
        return self.preview_with(mat_fn(self.matrix(cur))) if self.stage == 2 else []


class CopyTool(MoveTool):
    NAME = "KOPYALA"

    def stage_prompt(self):
        return "KOPYALA  Başlangıç noktası:" if self.stage == 1 else "KOPYALA  Hedef nokta (Enter: bitir):"

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()
        elif self.stage == 2:
            m = self.matrix(p)
            self.ed.replace([], [self.ed.transformed(e, m) for e in self.sel], select_new=False)

    def last(self):
        return self.pts[0] if self.pts else None


class RotateTool(ModifyTool):
    NAME = "DÖNDÜR"

    def stage_prompt(self):
        return "DÖNDÜR  Taban noktası:" if self.stage == 1 else "DÖNDÜR  Açı (derece yaz ya da tıkla):"

    def matrix(self, deg):
        b = self.pts[0]
        return Matrix44.chain(Matrix44.translate(-b[0], -b[1], 0), Matrix44.z_rotate(math.radians(deg)),
                              Matrix44.translate(b[0], b[1], 0))

    def angle_to(self, p):
        return math.degrees(math.atan2(p[1] - self.pts[0][1], p[0] - self.pts[0][0]))

    def apply(self, deg):
        m = self.matrix(deg)
        self.ed.replace(self.sel, [self.ed.transformed(e, m) for e in self.sel])
        self.ed.end_tool()

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()
        elif self.stage == 2:
            self.apply(self.angle_to(p))

    def on_number(self, v):
        if self.stage == 2:
            self.apply(v)
            return True
        return False

    def last(self):
        return self.pts[0] if self.pts else None

    def preview(self, cur):
        return self.preview_with(mat_fn(self.matrix(self.angle_to(cur)))) + [[self.pts[0], cur]] if self.stage == 2 else []


class ScaleTool(ModifyTool):
    NAME = "ÖLÇEKLE"

    def stage_prompt(self):
        return ["", "ÖLÇEKLE  Taban noktası:", "ÖLÇEKLE  Çarpan (sayı yaz) ya da referans uzunluğu için tıkla:",
                "ÖLÇEKLE  Yeni uzunluk için tıkla:"][self.stage]

    def matrix(self, k):
        b = self.pts[0]
        return Matrix44.chain(Matrix44.translate(-b[0], -b[1], 0), Matrix44.scale(k, k, k), Matrix44.translate(b[0], b[1], 0))

    def apply(self, k):
        if k <= 0:
            self.ed.message.emit("Ölçek çarpanı sıfırdan büyük olmalı.")
            return
        m = self.matrix(k)
        self.ed.replace(self.sel, [self.ed.transformed(e, m) for e in self.sel])
        self.ed.end_tool()

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()
        elif self.stage == 2:
            self.ref = math.dist(self.pts[0], p)
            if self.ref > EPS:
                self.next()
        elif self.stage == 3:
            self.apply(math.dist(self.pts[0], p) / self.ref)

    def on_number(self, v):
        if self.stage == 2:
            self.apply(v)
            return True
        return False

    def last(self):
        return self.pts[0] if self.pts else None

    def preview(self, cur):
        if self.stage == 3:
            return self.preview_with(mat_fn(self.matrix(math.dist(self.pts[0], cur) / self.ref)))
        return []


class MirrorTool(ModifyTool):
    NAME = "AYNALA"

    def stage_prompt(self):
        return ["", "AYNALA  Simetri ekseninin ilk noktası:", "AYNALA  Simetri ekseninin ikinci noktası:",
                "AYNALA  Kaynak nesneler silinsin mi? [E/H] <H>:"][self.stage]

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()
        elif self.stage == 2 and math.dist(p, self.pts[0]) > EPS:
            self.pts.append(p)
            self.next()

    def finish(self, delete_source):
        m = mirror_matrix(*self.pts)
        news = [self.ed.transformed(e, m) for e in self.sel]
        self.ed.replace(self.sel if delete_source else [], news)
        self.ed.end_tool()

    def on_text(self, text):
        if self.stage == 3:
            self.finish(text.strip().upper() in ("E", "EVET", "Y", "YES"))
        else:
            super().on_text(text)

    def on_enter(self):
        if self.stage == 3:
            self.finish(False)
        else:
            super().on_enter()

    def preview(self, cur):
        if self.stage == 2 and math.dist(cur, self.pts[0]) > EPS:
            return self.preview_with(mat_fn(mirror_matrix(self.pts[0], cur))) + [[self.pts[0], cur]]
        return []


class StretchTool(ModifyTool):
    NAME = "GERDİR"
    needs_selection = False

    def __init__(self, ed):
        super().__init__(ed)
        self.stage = 1
        self.rect = None

    def stage_prompt(self):
        return ["", "GERDİR  Çapraz pencerenin ilk köşesi:", "GERDİR  Çapraz pencerenin karşı köşesi:",
                "GERDİR  Taban noktası:", "GERDİR  Yeni nokta:"][self.stage]

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()
        elif self.stage == 2:
            x0, y0, x1, y1 = self.pts[0][0], self.pts[0][1], p[0], p[1]
            self.rect = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            self.sel = self.ed.select_window(self.rect, crossing=True)
            if not self.sel:
                self.ed.message.emit("Pencerede nesne yok.")
                self.ed.end_tool()
                return
            self.ed.set_selection(self.sel)
            self.base = None
            self.next()
        elif self.stage == 3:
            self.base = p
            self.next()
        elif self.stage == 4:
            self.apply(p[0] - self.base[0], p[1] - self.base[1])

    def last(self):
        return getattr(self, "base", None) if self.stage >= 4 else (self.pts[0] if self.stage == 2 else None)

    def inside(self, p):
        x0, y0, x1, y1 = self.rect
        return x0 <= p[0] <= x1 and y0 <= p[1] <= y1

    def stretched(self, e, dx, dy):
        """e'nin gerdirilmiş kopyası; pencerede hiçbir noktası yoksa None."""
        t, d = e.dxftype(), e.dxf
        n = e.copy()
        mv = lambda v: Vec3(v.x + dx, v.y + dy, v.z)
        if t == "LINE":
            a, b = self.inside(xy(d.start)), self.inside(xy(d.end))
            if not (a or b):
                return None
            if a:
                n.dxf.start = mv(d.start)
            if b:
                n.dxf.end = mv(d.end)
        elif t == "LWPOLYLINE":
            pts, hit = [], False
            for x, y, s, en, b in e.get_points("xyseb"):
                if self.inside((x, y)):
                    x, y, hit = x + dx, y + dy, True
                pts.append((x, y, s, en, b))
            if not hit:
                return None
            n.set_points(pts, format="xyseb")
        else:
            key = "center" if t in ("CIRCLE", "ARC") else "location" if t == "POINT" else "insert"
            if not d.hasattr(key) or not self.inside(xy(d.get(key))):
                return None
            n.transform(Matrix44.translate(dx, dy, 0))
        return n

    def apply(self, dx, dy):
        olds, news = [], []
        for e in self.sel:
            n = self.stretched(e, dx, dy)
            if n is not None:
                olds.append(e)
                news.append(n)
        if news:
            self.ed.replace(olds, news)
        self.ed.end_tool()

    def preview(self, cur):
        if self.stage == 2:
            a = self.pts[0]
            return [[a, (cur[0], a[1]), cur, (a[0], cur[1]), a]]
        if self.stage == 4 and self.base:
            dx, dy = cur[0] - self.base[0], cur[1] - self.base[1]
            out = []
            for e in self.sel:
                n = self.stretched(e, dx, dy)
                g = n and tools_geo(n)
                if g:
                    out += g.lines
            return out
        return []


def tools_geo(e):
    from .geometry import compute_geo
    return compute_geo(e)


class OffsetTool(ModifyTool):
    NAME = "ÖTELE"
    needs_selection = False

    def __init__(self, ed):
        super().__init__(ed)
        self.stage, self.dist, self.target = 1, None, None
        self.pre = [e for e in ed.selection if e.is_alive]        # önceden seçilmiş nesneler doğrudan ötelenir

    def stage_prompt(self):
        return {1: "ÖTELE  Mesafe (sayı yaz ya da iki nokta tıkla):",
                2: "ÖTELE  Ötelenecek nesneyi seçin (Enter: bitir):",
                3: "ÖTELE  Tarafı belirtmek için tıkla" + (f" ({len(self.pre)} seçili nesne):" if self.pre else ":")}[self.stage]

    def _distance_set(self, d):
        self.dist = d
        self.stage = 3 if self.pre else 2
        self.ed.toolChanged.emit()

    def on_number(self, v):
        if self.stage == 1 and v > 0:
            self.dist, self.stage = v, 3 if self.pre else 2
            self.ed.toolChanged.emit()
            return True
        return False

    def on_point(self, p):
        if self.stage == 1:
            if not self.pts:
                self.pts = [p]
                self.ed.toolChanged.emit()
            elif math.dist(self.pts[0], p) > EPS:
                self._distance_set(math.dist(self.pts[0], p))
        elif self.stage == 2:
            e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
            if e is None:
                self.ed.message.emit("Nesne bulunamadı.")
                return
            self.target, self.stage = e, 3
            self.ed.set_selection([e])
            self.ed.toolChanged.emit()
        elif self.stage == 3 and self.pre:
            news = [n for e in self.pre if (n := self.make(e, p)) is not None]
            if news:
                self.ed.replace([], news, select_new=False)
                self.ed.message.emit(f"{len(news)} nesne ötelendi.")
            else:
                self.ed.message.emit("Seçili nesneler bu mesafede ötelenemiyor.")
            self.ed.end_tool()
        elif self.stage == 3:
            n = self.make(self.target, p)
            if n is None:
                self.ed.message.emit("Bu nesne bu mesafede ötelenemiyor.")
            else:
                self.ed.replace([], [n], select_new=False)
            self.target, self.stage = None, 2
            self.ed.clear_selection()
            self.ed.toolChanged.emit()

    def last(self):
        return self.pts[0] if self.stage == 1 and self.pts else None

    def make(self, e, side):
        t, d, k = e.dxftype(), e.dxf, self.dist
        n = e.copy()
        if t == "LINE":
            a, b = xy(d.start), xy(d.end)
            L = math.dist(a, b)
            if L < EPS:
                return None
            nx, ny = -(b[1] - a[1]) / L, (b[0] - a[0]) / L
            s = 1 if (side[0] - a[0]) * nx + (side[1] - a[1]) * ny >= 0 else -1
            n.dxf.start, n.dxf.end = Vec3(a[0] + s * nx * k, a[1] + s * ny * k, 0), Vec3(b[0] + s * nx * k, b[1] + s * ny * k, 0)
            return n
        if t in ("XLINE", "RAY"):
            a, u = xy(d.start), xy(d.unit_vector)
            nx, ny = -u[1], u[0]
            s = 1 if (side[0] - a[0]) * nx + (side[1] - a[1]) * ny >= 0 else -1
            n.dxf.start = Vec3(a[0] + s * nx * k, a[1] + s * ny * k, 0)
            return n
        if t in ("CIRCLE", "ARC"):
            c = xy(d.center)
            r = d.radius + k if math.dist(c, side) > d.radius else d.radius - k
            if r <= EPS:
                return None
            n.dxf.radius = r
            return n
        if t == "LWPOLYLINE" and not has_bulge(e):
            from ezdxf.math import offset_vertices_2d
            pts = [xy(Vec3(x, y)) for x, y, *_ in e.get_points("xyseb")]
            best = None
            for sign in (1, -1):
                try:
                    cand = [(v.x, v.y) for v in offset_vertices_2d(pts, sign * k, e.closed)]
                except Exception:
                    continue
                if len(cand) < 2:
                    continue
                dist = min(point_seg_dist(side, a, b) for a, b in zip(cand, cand[1:] + ([cand[0]] if e.closed else [])[:1]))
                if best is None or dist < best[0]:
                    best = (dist, cand)
            if best is None:
                return None
            n.set_points(best[1], format="xy")
            return n
        if t == "LWPOLYLINE":
            from . import polyarc
            best = None
            for sign in (1, -1):
                v = polyarc.offset_poly(e, sign * k)
                if not v:
                    continue
                segs = [polyarc.Seg(v[i][:2], v[i + 1][:2], v[i][2]) for i in range(len(v) - 1)]
                if e.closed:
                    segs.append(polyarc.Seg(v[-1][:2], v[0][:2], v[-1][2]))
                dist = min(sg.dist(side) for sg in segs)
                if best is None or dist < best[0]:
                    best = (dist, v)
            if best is None:
                return None
            n.set_points(best[1], format="xyb")
            return n
        return None

    def preview(self, cur):
        if self.stage == 1 and self.pts:
            return [[self.pts[0], cur]]
        return []


def point_seg_dist(p, a, b):
    from .geometry import seg_dist
    return seg_dist(p, a, b)


class CutterTool(ModifyTool):
    """Kırp/uzat için ortak: önce kesen/sınır nesneleri seçilir, sonra hedeflere tıklanır."""
    NAME = ""

    def prompt(self):
        if self.stage == 0:
            return f"{self.NAME}  Sınır nesneleri seçin (Enter: hepsi):"
        return self.stage_prompt()

    def on_enter(self):
        if self.stage == 0:
            self.sel = list(self.ed.selection)
            self.stage, self.selecting = 1, False
            self.ed.clear_selection()
            self.ed.toolChanged.emit()
        else:
            self.ed.end_tool()

    def begin(self):
        if self.ed.selection:                                # önceden seçilmiş nesneler doğrudan sınır olur
            self.sel = [e for e in self.ed.selection if e.is_alive]
            self.stage, self.selecting = 1, False
            self.ed.clear_selection()
            self.ed.toolChanged.emit()

    def cutter_segments(self, exclude):
        """Sınır nesnelerinin doğru parçaları (hedefin kendisi hariç)."""
        ed = self.ed
        ed.ensure_index()
        ents = self.sel or [e for e, _ in ed.index.geo.values()]
        segs = []
        for e in ents:
            if e is exclude or not ed._selectable(e):
                continue
            g = ed.index.geo.get(id(e))
            if g and not g[1].boxlike:
                for pts in g[1].lines:
                    segs += list(zip(pts, pts[1:]))
        return segs

    def pick_target(self, p):
        e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
        if e is None:
            self.ed.message.emit("Nesne bulunamadı.")
        return e


class TrimTool(CutterTool):
    NAME = "KIRP"

    def stage_prompt(self):
        return "KIRP  Kırpılacak kısma tıklayın (Enter: bitir):"

    def on_point(self, p):
        if self.stage != 1:
            return
        e = self.pick_target(p)
        if e is None:
            return
        news = self.trim(e, p, self.cutter_segments(e))
        if news is None:
            self.ed.message.emit("Kırpılamadı: kesen sınır yok ya da nesne türü desteklenmiyor (çizgi, yay, daire, polilin).")
        else:
            self.ed.replace([e], news, select_new=False)

    def trim(self, e, click, segs):
        t = e.dxftype()
        if t == "LINE":
            return self.trim_line(e, click, segs)
        if t in ("ARC", "CIRCLE"):
            return self.trim_circular(e, click, segs)
        if t == "LWPOLYLINE":
            from . import polyarc
            pieces = polyarc.trim_poly(e, click, segs)
            if pieces is None:
                return None
            out = []
            for pl in pieces:
                m = e.copy()
                m.set_points(pl, format="xyb")
                m.closed = False
                out.append(m)
            return out
        return None

    @staticmethod
    def trim_line(e, click, segs):
        a, b = xy(e.dxf.start), xy(e.dxf.end)
        ts = sorted({r[0] for c, d in segs if (r := seg_seg(a, b, c, d)) and EPS < r[0] < 1 - EPS})
        if not ts:
            return None
        dx, dy = b[0] - a[0], b[1] - a[1]
        tc = max(0.0, min(1.0, ((click[0] - a[0]) * dx + (click[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        left, right = [t for t in ts if t < tc], [t for t in ts if t > tc]
        out, pieces = [], []
        if left:
            pieces.append((0.0, max(left)))
        if right:
            pieces.append((min(right), 1.0))
        for lo, hi in pieces:
            n = e.copy()
            p, q = lerp(a, b, lo), lerp(a, b, hi)
            n.dxf.start, n.dxf.end = Vec3(p[0], p[1], 0), Vec3(q[0], q[1], 0)
            out.append(n)
        return out

    @staticmethod
    def trim_circular(e, click, segs):
        d = e.dxf
        c, r = xy(d.center), d.radius
        ang = lambda q: math.atan2(q[1] - c[1], q[0] - c[0])
        if e.dxftype() == "ARC":
            a0 = math.radians(d.start_angle)
            sweep = (math.radians(d.end_angle) - a0) % (2 * math.pi) or 2 * math.pi
        else:
            a0, sweep = 0.0, 2 * math.pi
        u = lambda q: ((ang(q) - a0) % (2 * math.pi)) / sweep
        us = sorted({u(q) for s0, s1 in segs for q in seg_circle(s0, s1, c, r) if EPS < u(q) < 1 - EPS or (e.dxftype() == "CIRCLE" and u(q) < 1 - EPS)})
        uc = u(click)
        out = []
        mk = lambda lo, hi: _arc_like(e, c, r, a0 + lo * sweep, a0 + hi * sweep)
        if e.dxftype() == "ARC":
            left, right = [x for x in us if x < uc], [x for x in us if x > uc]
            if not us:
                return None
            if left:
                out.append(mk(0.0, max(left)))
            if right:
                out.append(mk(min(right), 1.0))
            return out
        if len(us) < 2:
            return None
        prev = max([x for x in us if x < uc] or [us[-1]])
        nxt = min([x for x in us if x > uc] or [us[0]])
        hi = prev + 1.0 if prev <= nxt else prev
        return [_arc_like(e, c, r, a0 + nxt * sweep, a0 + hi * sweep)]

    def preview(self, cur):
        return []


def _arc_like(e, c, r, a0, a1):
    """e'nin özniteliklerini koruyan yeni bir ARC (açılar radyan)."""
    n = e.copy()
    if e.dxftype() == "CIRCLE":
        from ezdxf.entities import Arc
        n = Arc.new(dxfattribs={k: v for k, v in e.dxf.all_existing_dxf_attribs().items() if k not in ("radius", "center", "handle", "owner")}, doc=e.doc)
        n.dxf.center, n.dxf.radius = Vec3(c[0], c[1], 0), r
    n.dxf.start_angle, n.dxf.end_angle = math.degrees(a0) % 360, math.degrees(a1) % 360
    return n


class ExtendTool(CutterTool):
    NAME = "UZAT"

    def stage_prompt(self):
        return "UZAT  Uzatılacak nesnenin ucuna yakın tıklayın (Enter: bitir):"

    def on_point(self, p):
        if self.stage != 1:
            return
        e = self.pick_target(p)
        if e is None:
            return
        n = self.extend(e, p, self.cutter_segments(e))
        if n is None:
            self.ed.message.emit("Uzatılamadı: yönde sınır yok ya da nesne türü desteklenmiyor (çizgi, açık polilin).")
        else:
            self.ed.replace([e], [n], select_new=False)

    @staticmethod
    def extend(e, click, segs):
        t = e.dxftype()
        if t == "LINE":
            pts = [xy(e.dxf.start), xy(e.dxf.end)]
        elif t == "LWPOLYLINE" and not e.closed:
            from . import polyarc
            v = polyarc.extend_poly(e, click, segs)
            if v is None:
                return None
            n = e.copy()
            n.set_points(v, format="xyb")
            return n
        else:
            return None
        # tıklamaya yakın uç
        end = 0 if math.dist(click, pts[0]) < math.dist(click, pts[-1]) else -1
        o = pts[end]
        q = pts[1] if end == 0 else pts[-2]
        L = math.dist(o, q)
        if L < EPS:
            return None
        d = ((o[0] - q[0]) / L, (o[1] - q[1]) / L)
        ts = [r for c, s in segs if (r := ray_seg(o, d, c, s)) is not None]
        if not ts:
            return None
        tt = min(ts)
        pts[end] = (o[0] + d[0] * tt, o[1] + d[1] * tt)
        n = e.copy()
        if t == "LINE":
            n.dxf.start, n.dxf.end = Vec3(pts[0][0], pts[0][1], 0), Vec3(pts[1][0], pts[1][1], 0)
        else:
            n.set_points(pts, format="xy")
        return n


class EraseTool(ModifyTool):
    NAME = "SİL"

    def ready(self):
        self.ed.erase(list(self.sel))
        self.ed.end_tool()


class ExplodeTool(ModifyTool):
    NAME = "PARÇALA"

    def ready(self):
        olds, news, skipped = [], [], 0
        for e in self.sel:
            if e.dxftype() in ("INSERT", "LWPOLYLINE", "POLYLINE", "DIMENSION", "MLINE", "LEADER"):
                try:
                    parts = list(e.virtual_entities())
                except Exception:
                    parts = []
                if parts:
                    olds.append(e)
                    news += parts
                    if e.dxftype() == "INSERT":        # nitelikler görünümü korunarak yazıya çevrilir
                        from .attribs import attrib_to_text
                        news += [attrib_to_text(a) for a in e.attribs]
                    continue
            skipped += 1
        if news:
            self.ed.replace(olds, news)
        msg = f"{len(olds)} nesne parçalandı ({len(news)} yeni nesne)." if news else "Parçalanabilir nesne yok."
        if skipped and news:
            msg += f" {skipped} nesne parçalanamadı."
        self.ed.message.emit(msg)
        self.ed.end_tool()


class BlockTool(ModifyTool):
    NAME = "BLOK"

    @property
    def text_input(self):
        return self.stage == 2

    def stage_prompt(self):
        return "BLOK  Taban (ekleme) noktası:" if self.stage == 1 else "BLOK  Blok adı:"

    def on_point(self, p):
        if self.stage == 1:
            self.pts = [p]
            self.next()

    def on_text(self, text):
        if self.stage == 2:
            self.make(text.strip())
        else:
            super().on_text(text)

    def make(self, name):
        ed, doc = self.ed, self.ed.cad.doc
        if not name or re.search(r'[<>/\\":;?*|,=`]', name):
            ed.message.emit("Geçersiz blok adı.")
            return
        if name in doc.blocks:
            ed.message.emit(f"“{name}” adında bir blok zaten var.")
            return
        bx, by = self.pts[0]
        m = Matrix44.translate(-bx, -by, 0)
        defs = [ed.transformed(e, m) for e in self.sel]
        base = (bx, by, 0)

        def build():
            blk = doc.blocks.new(name, base_point=base)
            for d in defs:
                blk.add_entity(d.copy())

        build()
        ed.replace(self.sel, [], select_new=False,
                   hooks=(lambda: doc.blocks.delete_block(name, safe=False), build))
        ed.message.emit(f"“{name}” bloğu oluşturuldu ({len(defs)} nesne). Eklemek için INSERT yazın.")
        ed.end_tool()


class InsertTool(ModifyTool):
    NAME = "BLOK EKLE"
    needs_selection = False

    @property
    def text_input(self):
        return self.stage == 1

    def __init__(self, ed):
        super().__init__(ed)
        self.stage, self.name, self.scale_, self.rot = 1, None, 1.0, 0.0

    def stage_prompt(self):
        if self.stage == 1:
            return "BLOK EKLE  Blok adı (? yazın: liste):"
        return f"BLOK EKLE  Ekleme noktası ({self.name}; S<ölçek> R<açı> yazılabilir, Enter: bitir):"

    def names(self):
        return sorted(b.name for b in self.ed.cad.doc.blocks if not b.name.startswith(("*", "_")))

    def on_text(self, text):
        t = text.strip()
        if self.stage == 1:
            if t == "?":
                self.ed.message.emit("Bloklar: " + (", ".join(self.names()) or "(yok)"))
            elif t in self.ed.cad.doc.blocks:
                self.name, self.stage = t, 2
                self.ed.toolChanged.emit()
            else:
                self.ed.message.emit(f"“{t}” adında blok yok. (? ile listele)")
            return
        m = re.fullmatch(r"([SsRr])\s*(-?\d+(?:\.\d+)?)", t)
        if m:
            v = float(m.group(2))
            if m.group(1).upper() == "S" and v != 0:
                self.scale_ = v
            elif m.group(1).upper() == "R":
                self.rot = v
            self.ed.message.emit(f"Ölçek: {self.scale_:g}  Açı: {self.rot:g}°")
        else:
            super().on_text(t)

    def on_point(self, p):
        if self.stage == 2:
            from .attribs import attdefs_of
            defs = attdefs_of(self.ed.cad.doc, self.name)
            if defs:                                   # nitelikler: değerleri pencere sorar, sonra eklenir
                self.ed.pending = ("attribs_insert", dict(name=self.name, p=p, scale=self.scale_, rot=self.rot), defs)
                self.ed.dialogRequested.emit("attribs_insert")
            else:
                self.ed.create("insert", name=self.name, p=p, scale=self.scale_, rot=self.rot)

    def preview(self, cur):
        return []


tools.TOOLS.update({"move": MoveTool, "copy": CopyTool, "rotate": RotateTool, "scale": ScaleTool,
                    "mirror": MirrorTool, "stretch": StretchTool, "offset": OffsetTool, "trim": TrimTool,
                    "extend": ExtendTool, "explode": ExplodeTool, "erase": EraseTool, "block": BlockTool, "insert": InsertTool})
