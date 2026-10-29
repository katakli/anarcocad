"""Yaylı (bulge'lu) polilin için kırp / uzat / ötele geometrisi."""
import math

TWO_PI = 2 * math.pi
EPS = 1e-9


class Seg:
    """Polilin parçası: doğru (bulge=0) ya da yay. Yay için c, r, a0 (başlangıç açısı), sweep (işaretli, rad)."""
    __slots__ = ("a", "b", "bulge", "c", "r", "a0", "sweep")

    def __init__(self, a, b, bulge=0.0):
        self.a, self.b = (a[0], a[1]), (b[0], b[1])
        ch = math.dist(a, b)
        if abs(bulge) > 1e-12 and ch > EPS:
            th = 4 * math.atan(bulge)
            off = (ch / 2) / math.tan(th / 2)
            nx, ny = -(b[1] - a[1]) / ch, (b[0] - a[0]) / ch
            self.c = ((a[0] + b[0]) / 2 + nx * off, (a[1] + b[1]) / 2 + ny * off)
            self.r = abs(ch / (2 * math.sin(th / 2)))
            self.a0 = math.atan2(a[1] - self.c[1], a[0] - self.c[0])
            self.sweep, self.bulge = th, bulge
        else:
            self.c = self.r = self.a0 = self.sweep = None
            self.bulge = 0.0

    @property
    def is_arc(self):
        return self.c is not None

    @property
    def sign(self):
        return 1 if self.sweep > 0 else -1

    def point(self, t):
        if not self.is_arc:
            return (self.a[0] + (self.b[0] - self.a[0]) * t, self.a[1] + (self.b[1] - self.a[1]) * t)
        ang = self.a0 + self.sweep * t
        return (self.c[0] + self.r * math.cos(ang), self.c[1] + self.r * math.sin(ang))

    def frac(self, ang):
        """Açıya karşılık gelen parametre (yay boyunca 0..1 arası ise yay üzerinde)."""
        return ((ang - self.a0) * self.sign % TWO_PI) / abs(self.sweep)

    def param_of(self, p):
        """p'nin parça üzerindeki en yakın parametresi (0..1)."""
        if not self.is_arc:
            dx, dy = self.b[0] - self.a[0], self.b[1] - self.a[1]
            return max(0.0, min(1.0, ((p[0] - self.a[0]) * dx + (p[1] - self.a[1]) * dy) / (dx * dx + dy * dy or 1)))
        t = self.frac(math.atan2(p[1] - self.c[1], p[0] - self.c[0]))
        if t <= 1:
            return t
        return 1.0 if t - 1 < (TWO_PI / abs(self.sweep) - t) else 0.0

    def dist(self, p):
        q = self.point(self.param_of(p))
        return math.dist(p, q)

    def sub_bulge(self, t0, t1):
        return math.tan(self.sweep * (t1 - t0) / 4) if self.is_arc else 0.0

    def hits(self, c, d):
        """c-d doğru parçasıyla kesişimlerin bu parçadaki parametreleri."""
        from .modify import seg_circle, seg_seg
        if not self.is_arc:
            r = seg_seg(self.a, self.b, c, d)
            return [r[0]] if r else []
        out = []
        for q in seg_circle(c, d, self.c, self.r):
            t = self.frac(math.atan2(q[1] - self.c[1], q[0] - self.c[0]))
            if t <= 1 + EPS:
                out.append(min(t, 1.0))
        return out


def segments(e):
    pts = e.get_points("xyseb")
    n = len(pts)
    nseg = n if e.closed else n - 1
    return [Seg(pts[i][:2], pts[(i + 1) % n][:2], pts[i][4]) for i in range(nseg)]


def vertices(segs, closed):
    v = [(s.a[0], s.a[1], s.bulge) for s in segs]
    if not closed:
        v.append((segs[-1].b[0], segs[-1].b[1], 0.0))
    return v


def _walk(segs, s0, s1):
    """s0'dan s1'e (parça indeksi + parametre) giden köşe listesi: [(x, y, bulge)]."""
    n = len(segs)
    if s1 <= s0:
        s1 += n
    out, s, k, t1 = [], s0, 0, 0.0
    while s < s1 - 1e-9:
        k = int(math.floor(s + 1e-12))
        nxt = min(k + 1, s1)
        sg, t0, t1 = segs[k % n], s - k, nxt - k
        if t1 - t0 > 1e-9:
            p = sg.point(t0)
            out.append((p[0], p[1], sg.sub_bulge(t0, t1)))
        s = nxt
    if not out:
        return None
    p = segs[k % n].point(t1)
    out.append((p[0], p[1], 0.0))
    return out


def trim_poly(e, click, cuts):
    """Kesen doğru parçalarına (cuts) göre tıklanan kısmı atar; köşe listeleri döndürür (kapalı: tek parça)."""
    segs = segments(e)
    n, closed = len(segs), bool(e.closed)
    if n < 1:
        return None
    ss = sorted({round(k + t, 9) for k, sg in enumerate(segs) for c, d in cuts for t in sg.hits(c, d)
                 if (EPS < k + t < n - EPS) or (closed and k + t < n - EPS)})
    if not ss:
        return None
    k = min(range(n), key=lambda i: segs[i].dist(click))
    sc = k + segs[k].param_of(click)
    left, right = [s for s in ss if s < sc], [s for s in ss if s > sc]
    pieces = []
    if closed:
        if len(ss) < 2:
            return None
        pieces.append(_walk(segs, min(right) if right else ss[0], max(left) if left else ss[-1]))
    else:
        if left:
            pieces.append(_walk(segs, 0.0, max(left)))
        if right:
            pieces.append(_walk(segs, min(right), float(n)))
    return [p for p in pieces if p and len(p) >= 2]


def extend_poly(e, click, cuts):
    """Açık polilinin tıklamaya yakın ucunu en yakın sınıra uzatır (yay ucu yay boyunca). Köşe listesi ya da None."""
    from .modify import ray_seg
    segs = segments(e)
    if e.closed or not segs:
        return None
    first, last = segs[0], segs[-1]
    at_start = math.dist(click, first.a) < math.dist(click, last.b)
    sg = first if at_start else last
    if not sg.is_arc:
        o, q = (sg.a, sg.b) if at_start else (sg.b, sg.a)
        L = math.dist(o, q)
        if L < EPS:
            return None
        d = ((o[0] - q[0]) / L, (o[1] - q[1]) / L)
        ts = [r for c, s in cuts if (r := ray_seg(o, d, c, s)) is not None]
        if not ts:
            return None
        x = (o[0] + d[0] * min(ts), o[1] + d[1] * min(ts))
        new = Seg(x, sg.b) if at_start else Seg(sg.a, x)
    else:
        from .modify import seg_circle
        base = sg.a0 if at_start else sg.a0 + sg.sweep
        best = None
        for c, d in cuts:
            for q in seg_circle(c, d, sg.c, sg.r):
                ang = math.atan2(q[1] - sg.c[1], q[0] - sg.c[0])
                delta = ((base - ang) if at_start else (ang - base)) * sg.sign % TWO_PI
                if delta > 1e-7 and (best is None or delta < best[0]):
                    best = (delta, q)
        if best is None or abs(sg.sweep) + best[0] >= TWO_PI - 1e-6:
            return None
        bulge = math.tan((abs(sg.sweep) + best[0]) / 4) * sg.sign
        new = Seg(best[1], sg.b, bulge) if at_start else Seg(sg.a, best[1], bulge)
    segs[0 if at_start else -1] = new
    return vertices(segs, False)


# ---- ötele ----
def _line_of(s):
    dx, dy = s.b[0] - s.a[0], s.b[1] - s.a[1]
    L = math.hypot(dx, dy)
    return s.a, (dx / L, dy / L)


def _inter(p, q):
    """İki parçanın taşıyıcı doğru/çemberlerinin kesişim noktaları."""
    if not p.is_arc and not q.is_arc:
        (o1, d1), (o2, d2) = _line_of(p), _line_of(q)
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-12:
            return []
        t = ((o2[0] - o1[0]) * d2[1] - (o2[1] - o1[1]) * d2[0]) / den
        return [(o1[0] + d1[0] * t, o1[1] + d1[1] * t)]
    if p.is_arc and q.is_arc:
        d = math.dist(p.c, q.c)
        if d < EPS or d > p.r + q.r or d < abs(p.r - q.r):
            return []
        a = (p.r ** 2 - q.r ** 2 + d * d) / (2 * d)
        h = math.sqrt(max(p.r ** 2 - a * a, 0.0))
        ux, uy = (q.c[0] - p.c[0]) / d, (q.c[1] - p.c[1]) / d
        mx, my = p.c[0] + ux * a, p.c[1] + uy * a
        return [(mx - uy * h, my + ux * h), (mx + uy * h, my - ux * h)]
    ln, ar = (p, q) if not p.is_arc else (q, p)
    o, d = _line_of(ln)
    fx, fy = o[0] - ar.c[0], o[1] - ar.c[1]
    B, C = 2 * (fx * d[0] + fy * d[1]), fx * fx + fy * fy - ar.r ** 2
    disc = B * B - 4 * C
    if disc < 0:
        return []
    return [(o[0] + d[0] * t, o[1] + d[1] * t) for t in ((-B - math.sqrt(disc)) / 2, (-B + math.sqrt(disc)) / 2)]


def _shift(s, d):
    """s'nin sola d kadar ötelenmişi (yay: eş merkezli); çökerse None."""
    if not s.is_arc:
        L = math.dist(s.a, s.b)
        nx, ny = -(s.b[1] - s.a[1]) / L * d, (s.b[0] - s.a[0]) / L * d
        return Seg((s.a[0] + nx, s.a[1] + ny), (s.b[0] + nx, s.b[1] + ny))
    r2 = s.r - s.sign * d
    if r2 <= EPS:
        return None
    k = r2 / s.r
    a = (s.c[0] + (s.a[0] - s.c[0]) * k, s.c[1] + (s.a[1] - s.c[1]) * k)
    b = (s.c[0] + (s.b[0] - s.c[0]) * k, s.c[1] + (s.b[1] - s.c[1]) * k)
    return Seg(a, b, s.bulge)


def _refit(s, a, b):
    """s ile aynı doğru/çember üzerinde yeni uçlar a, b."""
    if not s.is_arc:
        return Seg(a, b)
    delta = ((math.atan2(b[1] - s.c[1], b[0] - s.c[0]) - math.atan2(a[1] - s.c[1], a[0] - s.c[0])) * s.sign) % TWO_PI
    return Seg(a, b, s.sign * math.tan(delta / 4))


def offset_poly(e, d):
    """Polilini sola d (işaretli) öteler: köşe listesi ve kapalı bilgisi; olmazsa None."""
    segs = segments(e)
    closed = bool(e.closed)
    sh = [_shift(s, d) for s in segs]
    idx = [i for i, s in enumerate(sh) if s is not None]
    if not idx:
        return None
    A, B = {i: sh[i].a for i in idx}, {i: sh[i].b for i in idx}
    bridge = set()
    for m in range(len(idx) if closed else len(idx) - 1):
        i, j = idx[m], idx[(m + 1) % len(idx)]
        if i == j:
            continue
        xs = _inter(sh[i], sh[j])
        if xs:
            x = min(xs, key=lambda q: math.dist(q, B[i]))
            B[i] = A[j] = x
        elif math.dist(B[i], A[j]) > 1e-7:
            bridge.add(i)
    out = []
    for i in idx:
        s = _refit(sh[i], A[i], B[i])
        if not s.is_arc and not segs[i].is_arc:        # çizgi ters döndüyse ötelenemez
            o = segs[i]
            if (s.b[0] - s.a[0]) * (o.b[0] - o.a[0]) + (s.b[1] - s.a[1]) * (o.b[1] - o.a[1]) <= 0:
                return None
        out.append((s.a[0], s.a[1], s.bulge))
        if i in bridge:
            out.append((s.b[0], s.b[1], 0.0))
    if not closed:
        out.append((B[idx[-1]][0], B[idx[-1]][1], 0.0))
    return out
