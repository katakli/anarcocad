"""Varlık geometrisi: seçme (hit-test), pencere seçimi ve nesne yakalama noktaları.

Eğriler çokgene açılıp önbelleğe alınır; metin/blok/ölçü gibi karmaşık varlıklar sınır
kutusuyla (bbox) temsil edilir. Izgara tabanlı bir dizin, büyük çizimlerde yalnız
imlecin yakınındaki varlıkları taramayı sağlar."""
import math
from collections import defaultdict

from ezdxf import bbox as ezbbox
from ezdxf import path as ezpath

CURVES = {"LINE", "ARC", "CIRCLE", "ELLIPSE", "LWPOLYLINE", "POLYLINE", "SPLINE"}

# Blok tanımı başına içerik zarfı (blok koordinatında konveks örtü). Aynı bloğun her kopyası için içeriği yeniden açmak
# yerine bu noktalar kopyanın matrisiyle dönüştürülür: döndürme/ölçek ne olursa olsun kutu tam çıkar.
# Anahtar (belge, blok adı, içerik sayısı); dizin baştan kurulurken (REGEN, blok düzenleme) temizlenir.
_BLOCK_HULL = {}


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) <= 2:
        return pts
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def _block_hull(doc, name, depth=0):
    blk = doc.blocks.get(name)
    if blk is None or depth > 16:                           # derinlik sınırı: kendine başvuran bozuk bloklara karşı
        return None
    key = (id(doc), name, len(blk))
    if key in _BLOCK_HULL:
        return _BLOCK_HULL[key]
    from ezdxf import disassemble
    pts, rest = [], []
    try:
        for e in blk:
            t = e.dxftype()
            if t == "ATTDEF":
                continue
            if t == "INSERT" and e.dxf.get("row_count", 1) <= 1 and e.dxf.get("column_count", 1) <= 1:
                inner = _block_hull(doc, e.dxf.name, depth + 1)  # iç blok: kendi zarfı (önbellekten) dönüştürülür
                if inner is not None:
                    m = e.matrix44()
                    for x, y in inner:
                        v = m.transform((x, y, 0))
                        pts.append((v.x, v.y))
                    for a in e.attribs:
                        rest.append(a)
                    continue
            rest.append(e)
        for prim in disassemble.to_primitives(disassemble.recursive_decompose(rest)):
            pts.extend((round(v.x, 9), round(v.y, 9)) for v in prim.vertices())
        h = _hull(pts) if pts else []
    except Exception:
        h = None                                            # hesaplanamadı: eski (yavaş) yola düş
    _BLOCK_HULL[key] = h
    return h


def insert_bbox(e):
    """INSERT'ün sınır kutusu; blok zarfı önbellekten. None: önbellek yolu uygun değil (MINSERT vb.)."""
    d = e.dxf
    if d.get("row_count", 1) > 1 or d.get("column_count", 1) > 1 or e.doc is None:
        return None
    h = _block_hull(e.doc, d.name)
    if h is None:
        return None
    m = e.matrix44()
    xs, ys = [], []
    for x, y in h:
        v = m.transform((x, y, 0))
        xs.append(v.x); ys.append(v.y)
    if e.attribs:
        a = ezbbox.extents(e.attribs, fast=True)
        if a.has_data:
            xs += [a.extmin.x, a.extmax.x]; ys += [a.extmin.y, a.extmax.y]
    if not xs:
        return ()                                           # boş blok
    return (min(xs), min(ys), max(xs), max(ys))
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


def seg_hits_rect(a, b, rect):
    """a-b doğru parçası dikdörtgene (x0, y0, x1, y1) giriyor ya da değiyor mu (Liang-Barsky)."""
    x0, y0, x1, y1 = rect
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if pp == 0:
            if qq < 0:
                return False
        else:
            t = qq / pp
            if pp < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return True


def point_in_poly(poly, p):
    """Nokta çokgenin içinde mi (ışın yöntemi)."""
    x, y, n, inside = p[0], p[1], len(poly), False
    j = n - 1
    for i in range(n):
        xi, yi, xj, yj = poly[i][0], poly[i][1], poly[j][0], poly[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-300) + xi:
            inside = not inside
        j = i
    return inside


def seg_cross(a, b, c, d):
    """a-b ile c-d doğru parçaları kesişiyor mu."""
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2, d3, d4 = o(c, d, a), o(c, d, b), o(a, b, c), o(a, b, d)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 != d2 and d3 != d4


class Geo:
    """Tek varlığın geometrisi. Blok/ölçü içeriği (lines/boxes) pahalıdır: ilk kullanımda hesaplanır."""
    __slots__ = ("bbox", "_lines", "boxlike", "hit_box", "_boxes", "_loader", "_fills", "_osnap", "_pattern")

    def __init__(self, bbox, lines, boxlike, hit_box=True, boxes=(), loader=None, fills=()):
        # hit_box: kutunun içi de tıklanabilir (metin/hatch). Blok/ölçü gibi geniş kutulu
        # varlıklarda False: yalnız gerçek çizgilere yakın tıklama seçer.
        # boxes: blok içi metin kutuları (içi tıklanabilir). loader: (lines, boxes) üreten tembel hesap.
        self.bbox, self._lines, self.boxlike, self.hit_box, self._boxes, self._loader = bbox, lines, boxlike, hit_box, boxes, loader
        # fills: dolu çokgenler (düz tarama, SOLID, döndürülmüş yazı kutusu): içi tıklanabilir; birden çok çokgen çift-tek kuralıyla (adalar)
        self._fills = fills
        self._pattern = ()      # desenli taramanın desen çizgileri [(a, b)]: yalnız seçmede kullanılır (yakalama/vurgu değil)

    def _load(self):
        ld, self._loader = self._loader, None
        res = ld()
        lines, boxes = res[0], res[1]
        if lines is not None:
            self._lines, self._boxes = lines, boxes
            if len(res) > 2:
                self._fills = res[2]
            if len(res) > 3:
                self._pattern = res[3]

    @property
    def fills(self):
        if self._loader:
            self._load()
        return self._fills

    def in_fill(self, p):
        """Nokta dolu bölgenin içinde mi (çift-tek kuralı: adalar delik sayılır)."""
        f = self.fills
        return bool(f) and sum(point_in_poly(q, p) for q in f) % 2 == 1

    @property
    def pattern(self):
        if self._loader:
            self._load()
        return self._pattern

    @property
    def lines(self):
        if self._loader:
            self._load()
        return self._lines

    @property
    def boxes(self):
        if self._loader:
            self._load()
        return self._boxes

    def touches(self, rect):
        """Pencereye gerçekten değiyor mu (kutu örtüşmesi yetmez; çizgilerden biri pencereye girmeli)."""
        if self.boxlike and self.hit_box:
            return True
        if self.fills and self.in_fill((rect[0], rect[1])):
            return True
        for b in self.boxes:
            if b[0] <= rect[2] and b[2] >= rect[0] and b[1] <= rect[3] and b[3] >= rect[1]:
                return True
        for pts in self.lines:
            for a, b in zip(pts, pts[1:]):
                if seg_hits_rect(a, b, rect):
                    return True
        for a, b in self.pattern:
            if seg_hits_rect(a, b, rect):
                return True
        return False

    def hits_polyline(self, pl):
        """Çit (fence) çizgisine değiyor mu."""
        for a, b in zip(pl, pl[1:]):
            r = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
            if r[0] > self.bbox[2] or r[2] < self.bbox[0] or r[1] > self.bbox[3] or r[3] < self.bbox[1]:
                continue
            if self.boxlike and self.hit_box:
                if seg_hits_rect(a, b, self.bbox):
                    return True
                continue
            for pts in self.lines:
                for c, d in zip(pts, pts[1:]):
                    if seg_cross(a, b, c, d) or (seg_dist(c, a, b) < 1e-12) or (seg_dist(d, a, b) < 1e-12):
                        return True
            for bx in self.boxes:
                if seg_hits_rect(a, b, bx):
                    return True
            if self.fills and (self.in_fill(a) or self.in_fill(b)):
                return True
            for c, d in self.pattern:
                if seg_cross(a, b, c, d):
                    return True
        return False

    def inside_polygon(self, poly):
        """Tüm geometri çokgenin içinde mi."""
        x0, y0, x1, y1 = self.bbox
        if not all(point_in_poly(poly, c) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))):
            pts = [q for pl in self.lines for q in pl]
            return bool(pts) and all(point_in_poly(poly, q) for q in pts)
        return True

    def distance(self, p):
        if self.boxlike and self.hit_box:
            x0, y0, x1, y1 = self.bbox
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                return 0.0
        for b in self.boxes:
            if b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]:
                return 0.0
        if self.fills and self.in_fill(p):
            return 0.0
        best = math.inf
        for pts in self.lines:
            for a, b in zip(pts, pts[1:]):
                best = min(best, seg_dist(p, a, b))
        for a, b in self.pattern:
            best = min(best, seg_dist(p, a, b))
        return best


INF = 1e7            # XLINE/RAY seçme-yakalama için bu uzunlukta doğru parçası sayılır
INFINITE = ("XLINE", "RAY")


TEXTLIKE = {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}
MAX_VIRTUAL = 20000   # bundan fazla alt varlıklı blok/ölçü için kutu kenarına dönülür


def _text_box(v):
    """Metnin sınır kutusu (x0, y0, x1, y1); MTEXT'te tanımlı genişlik yerine yazının gerçek genişliği."""
    b = ezbbox.extents([v], fast=True)
    if not b.has_data:
        return None
    x0, y0, x1, y1 = b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y
    if v.dxftype() == "MTEXT" and abs(v.dxf.get("rotation", 0) or 0) < 1e-9 and not v.dxf.hasattr("text_direction"):
        try:
            from ezdxf.tools.text import estimate_mtext_extents
            w, _ = estimate_mtext_extents(v)
            if 0 < w < (x1 - x0) * 0.98:
                ap = v.dxf.get("attachment_point", 1)
                col = (ap - 1) % 3                      # 0 sol, 1 orta, 2 sağ
                if col == 0:
                    x1 = x0 + w
                elif col == 2:
                    x0 = x1 - w
                else:
                    cx = (x0 + x1) / 2; x0, x1 = cx - w / 2, cx + w / 2
        except Exception:
            pass
    return (x0, y0, x1, y1)


def _virtual_lines(e, depth=0, boxes=None):
    """Blok/ölçü içeriğinin gerçek çizgileri; metin gibi karmaşıklar kendi kutusuyla. Olmazsa None."""
    try:
        subs = list(e.virtual_entities())
    except Exception:
        return None
    if not subs or len(subs) > MAX_VIRTUAL or depth > 3:
        return None
    out = []
    doc = e.doc
    for v in subs:
        t = v.dxftype()
        try:
            if doc is not None and _layer_hidden(doc, v.dxf.get("layer", "0") if v.dxf.get("layer", "0") != "0" else e.dxf.get("layer", "0")):
                continue                                    # kapalı/dondurulmuş katmandaki blok içi nesne seçilmez
            if t in CURVES:
                p = ezpath.make_path(v)
                vs = list(p.control_vertices())
                if not vs:
                    continue
                diag = math.hypot(max(q.x for q in vs) - min(q.x for q in vs), max(q.y for q in vs) - min(q.y for q in vs))
                pts = [(q.x, q.y) for q in p.flattening(max(diag * 0.002, 1e-9))]
                if len(pts) >= 2:
                    out.append(pts)
            elif t in ("INSERT", "DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION"):
                sub = _virtual_lines(v, depth + 1, boxes)
                if sub is None:
                    return None
                out.extend(sub)
            else:
                b = _text_box(v)
                if b:
                    if boxes is not None:
                        boxes.append(b)                     # yazı: içi tıklanabilir kutu
                    else:
                        x0, y0, x1, y1 = b
                        out.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)])
        except Exception:
            return None
    return out or ([] if boxes else None)


def _entity_lines(e, boxes):
    t = e.dxftype()
    if t in ("INSERT", "DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION"):
        return _virtual_lines(e, 0, boxes)
    if t == "HATCH":
        try:
            return [[(q.x, q.y) for q in sp.flattening(0.01)] for sp in ezpath.make_path(e).sub_paths()] or None
        except Exception:
            return None
    try:
        subs = list(e.virtual_entities())                   # LEADER, MLINE, TOLERANCE vb.
    except Exception:
        return None
    if not subs or len(subs) > MAX_VIRTUAL:
        return None
    out = []
    for v in subs:
        if v.dxftype() in CURVES:
            try:
                out.append([(q.x, q.y) for q in ezpath.make_path(v).flattening(0.01)])
            except Exception:
                return None
    return out or None


MAX_PATTERN = 20000


def _hatch_pattern(e):
    """Taramanın desen çizgileri [(a, b)]; çok sıksa (MAX_PATTERN üstü) ya da hesaplanamazsa None."""
    from ezdxf.render import hatching
    out = []
    try:
        for a, b in hatching.hatch_entity(e):
            out.append(((a.x, a.y), (b.x, b.y)))
            if len(out) > MAX_PATTERN:
                return None
    except Exception:
        return None
    return out or None


def _text_angle(e):
    """Metnin dönüklüğü (derece); yok/0 ise None. Hizalı/sığdır TEXT için None (kutu ezdxf'ten)."""
    try:
        t = e.dxftype()
        if t == "TEXT" or t == "ATTRIB" or t == "ATTDEF":
            if e.dxf.get("halign", 0) in (3, 5):
                return None
            a = e.dxf.get("rotation", 0) or 0
        elif t == "MTEXT":
            if e.dxf.hasattr("text_direction"):
                v = e.dxf.text_direction
                a = math.degrees(math.atan2(v.y, v.x))
            else:
                a = e.dxf.get("rotation", 0) or 0
        else:
            return None
        return a if abs(a % 360) > 1e-6 and abs((a % 360) - 360) > 1e-6 else None
    except Exception:
        return None


def oriented_text_box(e):
    """Döndürülmüş metnin yazıyla dönen kutusu: dört köşe (kapalı çokgen) ya da None."""
    a = _text_angle(e)
    if a is None:
        return None
    try:
        c = e.copy()
        t = e.dxftype()
        if t == "MTEXT":
            if c.dxf.hasattr("text_direction"):
                c.dxf.discard("text_direction")
            c.dxf.rotation = 0
            o = e.dxf.insert
        else:
            c.dxf.rotation = 0
            o = e.dxf.align_point if (e.dxf.get("halign", 0) or e.dxf.get("valign", 0)) and e.dxf.hasattr("align_point") else e.dxf.insert
        tb = _text_box(c)
        if not tb:
            return None
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        x0, y0, x1, y1 = tb
        pts = []
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            dx, dy = x - o.x, y - o.y
            pts.append((o.x + dx * ca - dy * sa, o.y + dx * sa + dy * ca))
        return pts + [pts[0]]
    except Exception:
        return None


def _layer_hidden(doc, name):
    try:
        ly = doc.layers.get(name)
        return not ly.is_on() or ly.is_frozen()
    except Exception:
        return False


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
        if e.dxftype() in ("SOLID", "TRACE"):
            vs = [e.dxf.get(k) for k in ("vtx0", "vtx1", "vtx3", "vtx2")]        # DXF'te 3. ve 4. köşe yer değiştirmiş
            poly = [(v.x, v.y) for v in vs if v is not None]
            if len(poly) >= 3:
                xs, ys = [q[0] for q in poly], [q[1] for q in poly]
                return Geo((min(xs), min(ys), max(xs), max(ys)), [poly + [poly[0]]], False, True, (), None, [poly])
        if e.dxftype() == "MTEXT" and not ezbbox.extents([e], fast=True).has_data:     # boş MTEXT: yazı yüksekliği kadar çerçeve
            try:
                o, h = e.dxf.insert, float(e.dxf.get("char_height", 1) or 1)
                w = float(e.dxf.get("width", 0) or h)
                fr = (o.x, o.y - h, o.x + w, o.y)
                return Geo(fr, [[(fr[0], fr[1]), (fr[2], fr[1]), (fr[2], fr[3]), (fr[0], fr[3]), (fr[0], fr[1])]], True)
            except Exception:
                return None
        ib = insert_bbox(e) if e.dxftype() == "INSERT" else None
        if ib == ():
            return None
        if ib:
            x0, y0, x1, y1 = ib
            ext = None
        else:
            ext = ezbbox.extents([e], fast=True)
        if ib or ext.has_data:
            if not ib:
                x0, y0, x1, y1 = ext.extmin.x, ext.extmin.y, ext.extmax.x, ext.extmax.y
            t = e.dxftype()
            outline = [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
            if t in TEXTLIKE:                                # metin: kutusunun içi tıklanabilir (MTEXT'te yazı genişliğiyle)
                ob = oriented_text_box(e)
                if ob:                                       # döndürülmüş yazı: kutu yazıyla döner, içi dolu çokgen
                    xs, ys = [q[0] for q in ob], [q[1] for q in ob]
                    return Geo((min(xs), min(ys), max(xs), max(ys)), [ob], True, False, (), None, [ob[:-1]])
                tb = _text_box(e) or (x0, y0, x1, y1)
                return Geo(tb, [[(tb[0], tb[1]), (tb[2], tb[1]), (tb[2], tb[3]), (tb[0], tb[3]), (tb[0], tb[1])]], True)
            def load():                                      # gerçek çizgiler ilk kullanımda; yoksa yalnız kutu kenarı
                bx = []
                ln = _entity_lines(e, bx)
                if ln is None:
                    return (outline, [])
                if t == "HATCH":
                    polys = [pl[:-1] if len(pl) > 2 and pl[0] == pl[-1] else pl for pl in ln if len(pl) >= 3]
                    if e.dxf.get("solid_fill", 0):             # düz dolgu: içi de tıklanabilir
                        return (ln, bx, polys)
                    pat = _hatch_pattern(e)                    # desenli: desen çizgisine tıklanınca seçilir
                    if pat is None:                            # desen çok sık/okunamadı: ekranda dolu görünür, içi tıklanabilir
                        return (ln, bx, polys)
                    return (ln, bx, (), pat)
                return (ln, bx)
            return Geo((x0, y0, x1, y1), outline, True, False, (), load)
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
        self.geo, self.cells, self.big, self.infinite, self.cell_of = {}, defaultdict(set), set(), {}, {}      # yeniden kurulumda eskiyi at
        _BLOCK_HULL.clear()                                                                                  # blok tanımları değişmiş olabilir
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
