"""Varlık geometrisi: seçme (hit-test), pencere seçimi ve nesne yakalama noktaları.

Eğriler çokgene açılıp önbelleğe alınır; metin/blok/ölçü gibi karmaşık varlıklar sınır
kutusuyla (bbox) temsil edilir. Izgara tabanlı bir dizin, büyük çizimlerde yalnız
imlecin yakınındaki varlıkları taramayı sağlar."""
import math
from collections import defaultdict

from ezdxf import bbox as ezbbox
from ezdxf import path as ezpath

CURVES = {"LINE", "ARC", "CIRCLE", "ELLIPSE", "LWPOLYLINE", "POLYLINE", "SPLINE"}
GRID = 128           # ızgara hücre sayısı (bir kenarda)
BIG_CELLS = 400      # bundan fazla hücreye yayılan varlıklar "büyük" listesinde tutulur


def seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2)) if l2 else 0.0
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def nearest_on_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2)) if l2 else 0.0
    return (a[0] + t * dx, a[1] + t * dy)


class Geo:
    """Tek varlığın geometrisi."""
    __slots__ = ("bbox", "lines", "boxlike")

    def __init__(self, bbox, lines, boxlike):
        self.bbox, self.lines, self.boxlike = bbox, lines, boxlike

    def distance(self, p):
        if self.boxlike:
            x0, y0, x1, y1 = self.bbox
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                return 0.0
        best = math.inf
        for pts in self.lines:
            for a, b in zip(pts, pts[1:]):
                best = min(best, seg_dist(p, a, b))
        return best


INF = 1e7            # XLINE/RAY seçme-yakalama için bu uzunlukta doğru parçası sayılır
INFINITE = ("XLINE", "RAY")


def compute_geo(e):
    try:
        if e.dxftype() == "VIEWPORT":                       # düzen penceresi: kâğıt üzerinde dikdörtgen (ana pencere id=1 hariç)
            d = e.dxf
            if d.get("id", 0) == 1:
                return None
            c, w, h = d.center, d.width, d.height
            x0, y0, x1, y1 = c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2
            return Geo((x0, y0, x1, y1), [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]], False)
        if e.dxftype() in INFINITE:
            o, v = e.dxf.start, e.dxf.unit_vector
            a = (o.x - v.x * INF, o.y - v.y * INF) if e.dxftype() == "XLINE" else (o.x, o.y)
            b = (o.x + v.x * INF, o.y + v.y * INF)
            return Geo((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])), [[a, b]], False)
        if e.dxftype() in CURVES:
            p = ezpath.make_path(e)
            vs = list(p.control_vertices())
            xs, ys = [v.x for v in vs], [v.y for v in vs]
            diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys)) if vs else 1.0
            pts = [(v.x, v.y) for v in p.flattening(max(diag * 0.002, 1e-9))]
            if len(pts) >= 2:
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                return Geo((min(xs), min(ys), max(xs), max(ys)), [pts], False)
        ext = ezbbox.extents([e], fast=True)
        if ext.has_data:
            x0, y0, x1, y1 = ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y
            return Geo((x0, y0, x1, y1), [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]], True)
    except Exception:
        pass
    return None


def snap_points(e):
    """Nesne yakalama noktaları: [(x, y, tür)]."""
    t, d, out = e.dxftype(), e.dxf, []
    try:
        if t == "LINE":
            a, b = d.start, d.end
            out = [(a.x, a.y, "uç"), (b.x, b.y, "uç"), ((a.x + b.x) / 2, (a.y + b.y) / 2, "orta")]
        elif t == "CIRCLE":
            c, r = d.center, d.radius
            out = [(c.x, c.y, "merkez")] + [(c.x + r * math.cos(k * math.pi / 2), c.y + r * math.sin(k * math.pi / 2), "çeyrek") for k in range(4)]
        elif t == "ARC":
            c, r = d.center, d.radius
            a0, a1 = math.radians(d.start_angle), math.radians(d.end_angle)
            out = [(c.x, c.y, "merkez"), (c.x + r * math.cos(a0), c.y + r * math.sin(a0), "uç"),
                   (c.x + r * math.cos(a1), c.y + r * math.sin(a1), "uç")]
        elif t == "LWPOLYLINE":
            pts = [(x, y) for x, y, *_ in e.get_points("xy")]
            out = [(x, y, "uç") for x, y in pts]
            segs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if e.closed and len(pts) > 2 else [])
            out += [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, "orta") for a, b in segs]
        elif t == "POINT":
            out = [(d.location.x, d.location.y, "nokta")]
        elif t in ("INSERT", "TEXT", "MTEXT"):
            out = [(d.insert.x, d.insert.y, "ekleme")]
    except Exception:
        pass
    return out


class SpatialIndex:
    def __init__(self):
        self.geo = {}                       # id(e) -> (e, Geo)
        self.cells = defaultdict(set)       # (i, j) -> {id}
        self.big = set()
        self.infinite = {}                  # id -> varlık (XLINE/RAY; ızgaraya ve sınırlara girmez, ayrıca çizilir)
        self.cell_of = {}
        self.x0 = self.y0 = 0.0
        self.size = 1.0
        self.built = False

    def build(self, entities):
        items, inf = [], []
        for e in entities:
            g = compute_geo(e)
            if g:
                (inf if e.dxftype() in INFINITE else items).append((e, g))
        if items:
            x0 = min(g.bbox[0] for _, g in items); y0 = min(g.bbox[1] for _, g in items)
            x1 = max(g.bbox[2] for _, g in items); y1 = max(g.bbox[3] for _, g in items)
            self.x0, self.y0 = x0, y0
            self.size = max(x1 - x0, y1 - y0, 1e-6) / GRID
        for e, g in items + inf:
            self._insert(e, g)
        self.built = True

    def _range(self, b):
        s = self.size
        return (int((b[0] - self.x0) // s), int((b[1] - self.y0) // s),
                int((b[2] - self.x0) // s), int((b[3] - self.y0) // s))

    def _insert(self, e, g):
        k = id(e)
        self.geo[k] = (e, g)
        if e.dxftype() in INFINITE:
            self.infinite[k] = e
            self.big.add(k)
            return
        i0, j0, i1, j1 = self._range(g.bbox)
        if (i1 - i0 + 1) * (j1 - j0 + 1) > BIG_CELLS:
            self.big.add(k)
            return
        cells = [(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)]
        for c in cells:
            self.cells[c].add(k)
        self.cell_of[k] = cells

    def add(self, e):
        g = compute_geo(e)
        if g and self.built:
            self._insert(e, g)

    def remove(self, e):
        k = id(e)
        self.geo.pop(k, None)
        self.infinite.pop(k, None)
        self.big.discard(k)
        for c in self.cell_of.pop(k, ()):
            self.cells[c].discard(k)

    def query(self, rect):
        """rect = (x0, y0, x1, y1) ile sınır kutusu kesişen (varlık, Geo) çiftleri."""
        i0, j0, i1, j1 = self._range(rect)
        ids = set(self.big)
        if (i1 - i0 + 1) * (j1 - j0 + 1) > 4096:
            ids |= set(self.geo)
        else:
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    ids |= self.cells.get((i, j), set())
        for k in ids:
            e, g = self.geo[k]
            b = g.bbox
            if b[0] <= rect[2] and b[2] >= rect[0] and b[1] <= rect[3] and b[3] >= rect[1]:
                yield e, g
