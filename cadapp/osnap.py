"""Nesne yakalama geometrisi: her nesne için yakalama noktaları ve analitik parçalar (doğru / yay / çokgen).

Parçalar dünya koordinatındadır:
  ("L", a, b)                    doğru parçası
  ("A", c, r, start, sweep)      yay (saat yönü tersi, sweep ∈ (0, 2π]); çember sweep = 2π
  ("P", [noktalar])              tam ifadesi olmayan eğri (elips, spline): çokgene açılmış
Kesişim, dik, teğet ve en yakın bu parçalarla TAM hesaplanır (doğru/yay için yaklaşık değil).
Blok, ölçü ve çoklu leader içerikleri açılıp (iç içe en çok 4 kat) içerikleri de yakalanır."""
import math

TAU = 2 * math.pi
MAX_CONTENT = 5000        # bir bloğun açılacak en çok iç nesnesi (aşılırsa yalnız ekleme noktası)
COMPOSITE = {"INSERT", "DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION", "MULTILEADER", "LEADER", "MLINE"}


def _xy(v):
    return (float(v[0]), float(v[1]))


def _ang_in(ang, start, sweep):
    return (ang - start) % TAU <= sweep + 1e-12


def _pt(c, r, a):
    return (c[0] + r * math.cos(a), c[1] + r * math.sin(a))


def _arc_wcs(e, a0_deg, a1_deg):
    """ARC/CIRCLE: (merkez, yarıçap, başlangıç, sweep) dünya koordinatında (OCS -Z dahil)."""
    d = e.dxf
    r = float(d.radius)
    ocs = e.ocs()
    c = _xy(ocs.to_wcs(d.center))
    if a0_deg is None:
        return c, r, 0.0, TAU
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    sweep = (a1 - a0) % TAU or TAU
    if float(d.get("extrusion", (0, 0, 1))[2]) < 0:          # aynalı OCS: yön ters döner
        p0 = _xy(ocs.to_wcs((d.center[0] + r * math.cos(a1), d.center[1] + r * math.sin(a1), d.center[2])))
    else:
        p0 = _xy(ocs.to_wcs((d.center[0] + r * math.cos(a0), d.center[1] + r * math.sin(a0), d.center[2])))
    return c, r, math.atan2(p0[1] - c[1], p0[0] - c[0]), sweep


def _flat(e):
    from ezdxf import path as ezpath
    p = ezpath.make_path(e)
    vs = list(p.control_vertices())
    if not vs:
        return []
    diag = math.hypot(max(v.x for v in vs) - min(v.x for v in vs), max(v.y for v in vs) - min(v.y for v in vs)) or 1.0
    return [(v.x, v.y) for v in p.flattening(diag * 1e-4)]


def _simple(e, pts, prims, in_dim=False):
    """Tek (bileşik olmayan) nesnenin noktaları ve parçaları."""
    t, d = e.dxftype(), e.dxf
    if t == "LINE":
        a, b = _xy(d.start), _xy(d.end)
        pts += [(*a, "uç"), (*b, "uç"), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, "orta")]
        prims.append(("L", a, b))
    elif t in ("ARC", "CIRCLE"):
        c, r, s, sw = _arc_wcs(e, d.start_angle, d.end_angle) if t == "ARC" else _arc_wcs(e, None, None)
        pts.append((*c, "merkez"))
        if t == "ARC":
            pts += [(*_pt(c, r, s), "uç"), (*_pt(c, r, s + sw), "uç"), (*_pt(c, r, s + sw / 2), "orta")]
        for k in range(4):
            if _ang_in(k * math.pi / 2, s, sw):
                pts.append((*_pt(c, r, k * math.pi / 2), "çeyrek"))
        prims.append(("A", c, r, s, sw))
    elif t in ("LWPOLYLINE", "POLYLINE"):
        if t == "POLYLINE" and not e.is_2d_polyline:
            vs = [_xy(v.dxf.location) for v in e.vertices]
            for a, b in zip(vs, vs[1:] + ([vs[0]] if e.is_closed and len(vs) > 2 else [])):
                pts += [(*a, "uç"), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, "orta")]
                prims.append(("L", a, b))
            if vs:
                pts.append((*vs[-1], "uç"))
            return
        for v in e.virtual_entities():                          # LINE / ARC parçaları, dünya koordinatında
            sub_p = []
            _simple(v, sub_p, prims)
            for x, y, k in sub_p:
                if k in ("uç", "orta") or (k == "merkez" and v.dxftype() == "ARC"):
                    pts.append((x, y, k))
    elif t == "ELLIPSE":
        ct = e.construction_tool()
        c = _xy(ct.center)
        pts.append((*c, "merkez"))
        s, en = float(d.start_param), float(d.end_param)
        sweep = (en - s) % TAU or TAU
        for k in range(4):
            if _ang_in(k * math.pi / 2, s, sweep):
                pts.append((*_xy(next(iter(ct.vertices([k * math.pi / 2])))), "çeyrek"))
        if sweep < TAU - 1e-9:
            a, b = (_xy(v) for v in ct.vertices([s, en]))
            pts += [(*a, "uç"), (*b, "uç")]
        prims.append(("P", _flat(e)))
    elif t == "SPLINE":
        fl = _flat(e)
        if fl:
            if math.dist(fl[0], fl[-1]) > 1e-9:
                pts += [(*fl[0], "uç"), (*fl[-1], "uç")]
            prims.append(("P", fl))
    elif t == "POINT":
        pts.append((*_xy(d.location), "nokta"))
    elif t in ("TEXT", "MTEXT", "ATTRIB"):
        if not in_dim:
            pts.append((*_xy(d.insert), "ekleme"))
    elif t in ("SOLID", "TRACE", "3DFACE"):
        if in_dim:
            return                                              # ölçü oku: yakalanmaz
        vs = [_xy(d.get(k)) for k in ("vtx0", "vtx1", "vtx3", "vtx2") if d.hasattr(k)]
        pts += [(*v, "uç") for v in vs]
        prims += [("L", a, b) for a, b in zip(vs, vs[1:] + vs[:1])]
    elif t in ("XLINE", "RAY"):
        from .geometry import INF
        o, u = _xy(d.start), _xy(d.unit_vector)
        pts.append((*o, "orta" if t == "XLINE" else "uç"))
        a = (o[0] - u[0] * INF, o[1] - u[1] * INF) if t == "XLINE" else o
        prims.append(("L", a, (o[0] + u[0] * INF, o[1] + u[1] * INF)))


def compute(e, depth=0, budget=None):
    """(noktalar [(x, y, tür)], parçalar) — dünya koordinatında."""
    pts, prims = [], []
    t = e.dxftype()
    budget = budget if budget is not None else [MAX_CONTENT]
    try:
        if t in COMPOSITE:
            d = e.dxf
            if t == "INSERT":
                pts.append((*_xy(d.insert), "ekleme"))
                for a in e.attribs:
                    pts.append((*_xy(a.dxf.insert), "ekleme"))
            if t in ("DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION"):
                for k in ("defpoint", "defpoint2", "defpoint3", "defpoint4", "defpoint5"):
                    if d.hasattr(k):
                        pts.append((*_xy(d.get(k)), "nokta"))
            if depth > 4:
                return pts, prims
            in_dim = t in ("DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION", "MULTILEADER", "LEADER")
            for v in e.virtual_entities():
                budget[0] -= 1
                if budget[0] < 0:
                    break
                if v.dxftype() in ("ATTDEF", "HATCH", "WIPEOUT", "IMAGE"):
                    continue
                if v.dxftype() in COMPOSITE:
                    sp, spr = compute(v, depth + 1, budget)
                    pts += sp; prims += spr
                else:
                    _simple(v, pts, prims, in_dim)
        else:
            _simple(e, pts, prims)
    except Exception:
        pass
    return pts, prims


def cached(e, g):
    """Geo üzerinde önbellekli (noktalar, parçalar)."""
    if g is None:
        return compute(e)
    c = getattr(g, "_osnap", None)
    if c is None:
        c = compute(e)
        try:
            g._osnap = c
        except AttributeError:
            pass
    return c


# ---- parça geometrisi ----
def prim_near(p, pt, ap):
    """Parça imlecin ap yakınından geçiyor mu (kaba kutu sınaması)."""
    if p[0] == "L":
        (ax, ay), (bx, by) = p[1], p[2]
        return min(ax, bx) - ap <= pt[0] <= max(ax, bx) + ap and min(ay, by) - ap <= pt[1] <= max(ay, by) + ap
    if p[0] == "A":
        return abs(math.dist(p[1], pt) - p[2]) <= ap
    return any(min(a[0], b[0]) - ap <= pt[0] <= max(a[0], b[0]) + ap and min(a[1], b[1]) - ap <= pt[1] <= max(a[1], b[1]) + ap
               for a, b in zip(p[1], p[1][1:]))


def as_lines(p):
    """Parçanın doğru parçaları (uzantı/paralel kılavuzları ve çokgenler için)."""
    if p[0] == "L":
        return [(p[1], p[2])]
    if p[0] == "P":
        return list(zip(p[1], p[1][1:]))
    c, r, s, sw = p[1:]
    n = max(8, int(sw / TAU * 96))
    q = [_pt(c, r, s + sw * i / n) for i in range(n + 1)]
    return list(zip(q, q[1:]))


def _seg_seg(a, b, c, d):
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-15:
        return []
    qx, qy = c[0] - a[0], c[1] - a[1]
    t, u = (qx * sy - qy * sx) / den, (qx * ry - qy * rx) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return [(a[0] + rx * t, a[1] + ry * t)]
    return []


def _line_circle(a, b, c, r):
    dx, dy = b[0] - a[0], b[1] - a[1]
    fx, fy = a[0] - c[0], a[1] - c[1]
    A = dx * dx + dy * dy
    if A < 1e-24:
        return []
    B = 2 * (fx * dx + fy * dy)
    C = fx * fx + fy * fy - r * r
    disc = B * B - 4 * A * C
    if disc < -1e-12 * max(1.0, B * B):
        return []
    disc = math.sqrt(max(disc, 0.0))
    out = []
    for t in {(-B - disc) / (2 * A), (-B + disc) / (2 * A)}:
        if -1e-9 <= t <= 1 + 1e-9:
            out.append((a[0] + dx * t, a[1] + dy * t))
    return out


def _circle_circle(c1, r1, c2, r2):
    d = math.dist(c1, c2)
    if d < 1e-12 or d > r1 + r2 + 1e-12 or d < abs(r1 - r2) - 1e-12:
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0.0))
    mx, my = c1[0] + a * (c2[0] - c1[0]) / d, c1[1] + a * (c2[1] - c1[1]) / d
    ox, oy = -(c2[1] - c1[1]) / d * h, (c2[0] - c1[0]) / d * h
    return [(mx + ox, my + oy)] + ([(mx - ox, my - oy)] if h > 1e-12 else [])


def _on_arc(p, q):
    c, r, s, sw = p[1:]
    return _ang_in(math.atan2(q[1] - c[1], q[0] - c[0]), s, sw)


def intersections(p, q):
    """İki parçanın kesişim noktaları (doğru/yay tam)."""
    if p[0] == "P" or q[0] == "P":
        out = []
        for a, b in as_lines(p):
            for c, d in as_lines(q):
                out += _seg_seg(a, b, c, d)
        return out
    if p[0] == "L" and q[0] == "L":
        return _seg_seg(p[1], p[2], q[1], q[2])
    if p[0] == "A" and q[0] == "L":
        p, q = q, p
    if p[0] == "L":
        return [x for x in _line_circle(p[1], p[2], q[1], q[2]) if _on_arc(q, x)]
    return [x for x in _circle_circle(p[1], p[2], q[1], q[2]) if _on_arc(p, x) and _on_arc(q, x)]


def nearest(p, pt):
    if p[0] == "A":
        c, r, s, sw = p[1:]
        a = math.atan2(pt[1] - c[1], pt[0] - c[0])
        if _ang_in(a, s, sw):
            return _pt(c, r, a)
        e0, e1 = _pt(c, r, s), _pt(c, r, s + sw)
        return e0 if math.dist(e0, pt) <= math.dist(e1, pt) else e1
    best = None
    for a, b in as_lines(p):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        u = 0.0 if L2 < 1e-24 else max(0.0, min(1.0, ((pt[0] - a[0]) * dx + (pt[1] - a[1]) * dy) / L2))
        q = (a[0] + dx * u, a[1] + dy * u)
        if best is None or math.dist(q, pt) < math.dist(best, pt):
            best = q
    return best


def perpendiculars(p, last):
    """Son noktadan parçaya dik ayaklar."""
    if p[0] == "A":
        c, r, s, sw = p[1:]
        if math.dist(last, c) < 1e-12:
            return []
        b = math.atan2(last[1] - c[1], last[0] - c[0])
        return [_pt(c, r, a) for a in (b, b + math.pi) if _ang_in(a, s, sw)]
    out = []
    for a, b in as_lines(p):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        if L2 < 1e-24:
            continue
        u = ((last[0] - a[0]) * dx + (last[1] - a[1]) * dy) / L2
        if -1e-9 <= u <= 1 + 1e-9:
            out.append((a[0] + u * dx, a[1] + u * dy))
    return out


def tangents(p, last):
    if p[0] != "A":
        return []
    c, r, s, sw = p[1:]
    L = math.dist(last, c)
    if L <= r:
        return []
    b = math.atan2(last[1] - c[1], last[0] - c[0])
    da = math.acos(r / L)
    return [_pt(c, r, a) for a in (b + da, b - da) if _ang_in(a, s, sw)]


def common_tangents(p, q):
    """İki yay/çemberin ortak teğetleri: [(p üzerindeki nokta, q üzerindeki nokta)] (yayların dışında kalanlar atılır)."""
    (c1, r1), (c2, r2) = (p[1], p[2]), (q[1], q[2])
    dx, dy = c2[0] - c1[0], c2[1] - c1[1]
    z = dx * dx + dy * dy
    if z < 1e-24:
        return []
    out = []
    for i in (-1, 1):
        for j in (-1, 1):
            r = r2 * j - r1 * i
            dd = z - r * r
            if dd < -1e-12 * z:
                continue
            dd = math.sqrt(max(dd, 0.0))
            a, b = (dx * r + dy * dd) / z, (dy * r - dx * dd) / z      # birim normal; doğru: a·x + b·y + c = 0
            c = r1 * i - (a * c1[0] + b * c1[1])
            t1 = (c1[0] - a * (a * c1[0] + b * c1[1] + c), c1[1] - b * (a * c1[0] + b * c1[1] + c))
            t2 = (c2[0] - a * (a * c2[0] + b * c2[1] + c), c2[1] - b * (a * c2[0] + b * c2[1] + c))
            if math.dist(t1, t2) < 1e-12 or not _on_arc(p, t1) or not _on_arc(q, t2):
                continue
            if all(math.dist(t1, o[0]) > 1e-9 or math.dist(t2, o[1]) > 1e-9 for o in out):
                out.append((t1, t2))
    return out


def resolve_deferred(kind, prim, pick, other):
    """Ertelenmiş dik/teğet başlangıcı: 'other' noktasına göre nesne üzerindeki nokta (pick'e en yakın çözüm) ya da None."""
    sols = perpendiculars(prim, other) if kind == "dik" else tangents(prim, other)
    return min(sols, key=lambda q: math.dist(q, pick)) if sols else None
