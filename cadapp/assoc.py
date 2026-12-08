"""Ölçülerin nesnelere bağlanması (ilişkilendirme).

Kaynak nesnelere XDATA ile kalıcı bir kimlik (UID) verilir; ölçü, uzantı noktalarının hangi nesnenin hangi noktasına
(uç, köşe, merkez …) bağlı olduğunu kendi XDATA'sında tutar. Nesne değişince (taşı, gerdir, kırp …) ölçü yeniden hesaplanır.
Bu bağ AnarcoCAD'e özgüdür; AutoCAD dosyayı açınca ölçüleri ilişkili saymaz (ölçüler yine doğru görünür)."""
import math
import uuid

from ezdxf.entities.dimstyleoverride import DimStyleOverride
from ezdxf.math import Vec3

from .grips import _aligned, grips_for

APPID = "ANARCOCAD"
TOL = 1e-4


class Ref:
    __slots__ = ("slot", "uid", "kind", "idx", "x", "y")

    def __init__(self, slot, uid, kind, idx, x, y):
        self.slot, self.uid, self.kind, self.idx, self.x, self.y = slot, uid, kind, idx, x, y


def ensure_appid(doc):
    if APPID not in doc.appids:
        doc.appids.add(APPID)


def _tags(e):
    if not e.has_xdata(APPID):
        return []
    return [t.value for t in e.get_xdata(APPID) if t.code == 1000]


def uid_of(e):
    for v in _tags(e):
        if v.startswith("UID:"):
            return v[4:]
    return None


def new_uid():
    return uuid.uuid4().hex[:10]


def set_uid(e, uid):
    ensure_appid(e.doc)
    e.set_xdata(APPID, [(1000, "UID:" + uid)])


def clear(e):
    if e.has_xdata(APPID):
        e.discard_xdata(APPID)


def refs_of(dim):
    out = {}
    for v in _tags(dim):
        if v.startswith("REF|"):
            try:
                _, slot, uid, kind, idx, x, y = v.split("|")
                out[slot] = Ref(slot, uid, kind, int(idx), float(x), float(y))
            except ValueError:
                continue
    return out


def set_refs(dim, refs):
    tags = [(1000, f"REF|{r.slot}|{r.uid}|{r.kind}|{r.idx}|{r.x!r}|{r.y!r}") for r in refs.values()]
    if tags:
        ensure_appid(dim.doc)
        dim.set_xdata(APPID, tags)
    else:
        clear(dim)


def drop_slot(dim, slot):
    refs = refs_of(dim)
    if refs.pop(slot, None) is not None:
        set_refs(dim, refs)


def slot_attrs(dxf):
    """Ölçü türüne göre {yuva: defpoint öznitelik adı}; yarıçap/çap için tek 'c' (daire) yuvası ayrıca ele alınır."""
    t = dxf.dimtype & 7
    if t in (0, 1):
        return {"p2": "defpoint2", "p3": "defpoint3"}
    if t == 5:
        return {"a1": "defpoint2", "a2": "defpoint3", "ac": "defpoint4"}
    return {}


def _xy(v):
    return (v.x, v.y)


def source_point(e, kind, idx):
    """e'nin (kind, idx) noktası; yoksa None. 'circle': daire/yayın merkezi."""
    if kind == "circle":
        return _xy(e.dxf.center) if e.dxftype() in ("CIRCLE", "ARC") else None
    for g in grips_for(e):
        if g.kind == kind and g.idx == idx:
            return g.pt
    return None


# ---- oluşturma sırasında bağ bulma ----
def find_source(ed, pt, prefer=None):
    ed.ensure_index()
    best = None
    for e, _g in ed.index.query((pt[0] - TOL, pt[1] - TOL, pt[0] + TOL, pt[1] + TOL)):
        if e.dxftype() == "DIMENSION" or not e.is_alive:
            continue
        for g in grips_for(e):
            d = math.dist(g.pt, pt)
            if d <= TOL:
                key = (0 if e is prefer else 1, d)
                if best is None or key < best[0]:
                    best = (key, e, g.kind, g.idx)
    return best


def _find_round(ed, c, r):
    ed.ensure_index()
    for e, _g in ed.index.query((c[0] - r, c[1] - r, c[0] + r, c[1] + r)):
        if e.dxftype() in ("CIRCLE", "ARC") and e.is_alive and math.dist(_xy(e.dxf.center), c) <= TOL and abs(e.dxf.radius - r) <= TOL:
            return e
    return None


def find_refs(ed, dim, snap_ent=None):
    """Yeni ölçünün tanım noktalarıyla çakışan kaynak nesneleri bulur: [(Ref (uid'siz), kaynak nesne)]."""
    d = dim.dxf
    out = []
    t = d.dimtype & 7
    if t in (3, 4):
        if t == 4:
            c, r = _xy(d.defpoint), math.dist(_xy(d.defpoint), _xy(d.defpoint4))
        else:
            a, b = _xy(d.defpoint), _xy(d.defpoint4)
            c, r = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b) / 2
        e = _find_round(ed, c, r)
        if e is not None:
            out.append((Ref("c", "", "circle", 0, c[0], c[1]), e))
        return out
    for slot, attr in slot_attrs(d).items():
        pt = _xy(d.get(attr))
        hit = find_source(ed, pt, (snap_ent or {}).get((round(pt[0], 6), round(pt[1], 6))))
        if hit:
            _k, e, kind, idx = hit
            out.append((Ref(slot, "", kind, idx, pt[0], pt[1]), e))
    return out


# ---- yeniden hesap ----
def _unit(a, b):
    L = math.dist(a, b)
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L) if L > 1e-12 else None


def retarget(d, pts=None, circle=None):
    """Ölçünün kopyasını yeni tanım noktalarıyla yeniden çizer. pts: {öznitelik: (x, y)}, circle: (merkez, yarıçap).
    Geçersizse (sıfır uzunluk gibi) None."""
    dd = d.dxf
    n = d.copy()
    nd = n.dxf
    t = dd.dimtype & 7
    user_text = bool(dd.dimtype & 128)
    o = DimStyleOverride(n)
    tm = _xy(dd.text_midpoint)
    shift = (0.0, 0.0)
    if t in (0, 1):
        p2o, p3o, bo = _xy(dd.defpoint2), _xy(dd.defpoint3), _xy(dd.defpoint)
        p2n, p3n = (pts or {}).get("defpoint2", p2o), (pts or {}).get("defpoint3", p3o)
        al = _aligned(dd)
        if al:
            u_old, u_new = _unit(p2o, p3o), _unit(p2n, p3n)
        else:
            a = math.radians(dd.angle)
            u_old = u_new = (math.cos(a), math.sin(a))
        if u_old is None or u_new is None:
            return None
        off = (bo[0] - p3o[0]) * -u_old[1] + (bo[1] - p3o[1]) * u_old[0]
        bn = (p3n[0] - u_new[1] * off, p3n[1] + u_new[0] * off)
        nd.defpoint2, nd.defpoint3, nd.defpoint = Vec3(p2n[0], p2n[1], 0), Vec3(p3n[0], p3n[1], 0), Vec3(bn[0], bn[1], 0)
        if al:
            nd.angle = math.degrees(math.atan2(u_new[1], u_new[0]))
        shift = ((p2n[0] + p3n[0] - p2o[0] - p3o[0]) / 2, (p2n[1] + p3n[1] - p2o[1] - p3o[1]) / 2)
    elif t == 5:
        co = _xy(dd.defpoint4)
        p = pts or {}
        for attr in ("defpoint2", "defpoint3", "defpoint4"):
            if attr in p:
                setattr(nd, attr, Vec3(p[attr][0], p[attr][1], 0))
        cn = p.get("defpoint4", co)
        b = _xy(dd.defpoint)
        shift = (cn[0] - co[0], cn[1] - co[1])
        nd.defpoint = Vec3(b[0] + shift[0], b[1] + shift[1], 0)
    elif t in (3, 4) and circle is not None:
        (cx, cy), r = circle
        if t == 4:
            co = _xy(dd.defpoint)
            u = _unit(co, _xy(dd.defpoint4)) or (1.0, 0.0)
            nd.defpoint, nd.defpoint4 = Vec3(cx, cy, 0), Vec3(cx + u[0] * r, cy + u[1] * r, 0)
        else:
            a, b = _xy(dd.defpoint), _xy(dd.defpoint4)
            co = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            u = _unit(co, a) or (1.0, 0.0)
            nd.defpoint, nd.defpoint4 = Vec3(cx + u[0] * r, cy + u[1] * r, 0), Vec3(cx - u[0] * r, cy - u[1] * r, 0)
        shift = (cx - co[0], cy - co[1])
    else:
        return None
    if user_text:
        o.user_location_override(Vec3(tm[0] + shift[0], tm[1] + shift[1], 0))
    o.render()
    n.virtual_block_content = None
    from .dimbreak import reapply
    reapply(n, d)
    return n


def apply_sources(d, changed):
    """d ölçüsünün, kaynağı değişen (uid → yeni nesne) bağlarına göre yeni hali: (yeni ölçü ya da None, güncel bağlar).
    Hiçbir tanım noktası değişmediyse yeni ölçü None olur (yalnız bağ koordinatları yenilenir)."""
    refs = refs_of(d)
    attrs = slot_attrs(d.dxf)
    pts, circle, lost = {}, None, []
    for slot, r in refs.items():
        e = changed.get(r.uid)
        if e is None:
            continue
        p = source_point(e, r.kind, r.idx)
        if p is None:
            lost.append(slot)
            continue
        r.x, r.y = p
        if slot == "c":
            circle = ((p[0], p[1]), e.dxf.radius)
        elif math.dist(p, _xy(d.dxf.get(attrs[slot]))) > TOL:
            pts[attrs[slot]] = p
    for s in lost:
        refs.pop(s)
    nd = None
    if circle is not None:
        t = d.dxf.dimtype & 7
        cur = _xy(d.dxf.defpoint) if t == 4 else None
        if t == 4:
            cc, rr = _xy(d.dxf.defpoint), math.dist(_xy(d.dxf.defpoint), _xy(d.dxf.defpoint4))
        else:
            a, b = _xy(d.dxf.defpoint), _xy(d.dxf.defpoint4)
            cc, rr = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), math.dist(a, b) / 2
        if math.dist(cc, circle[0]) > TOL or abs(rr - circle[1]) > TOL:
            nd = retarget(d, circle=circle)
    elif pts:
        nd = retarget(d, pts=pts)
    return nd, refs


def validate_moved(n, changed):
    """Yeni (taşınmış/kopyalanmış) ölçü n için: kaynağı aynı işlemde değişenlerin bağını güncelle, diğerlerinden
    tanım noktası artık uyuşmayanları kopar. (yeni ölçü, bağlar) döndürür; n yeniden çizilebilir."""
    refs = refs_of(n)
    if not refs:
        return n
    attrs = slot_attrs(n.dxf)
    nd, new_refs = apply_sources(n, changed) if any(r.uid in changed for r in refs.values()) else (None, dict(refs))
    cur = nd if nd is not None else n
    attrs = slot_attrs(cur.dxf)
    for slot, r in list(new_refs.items()):
        if r.uid in changed:
            continue
        if slot == "c":
            t = cur.dxf.dimtype & 7
            c = _xy(cur.dxf.defpoint) if t == 4 else ((cur.dxf.defpoint.x + cur.dxf.defpoint4.x) / 2, (cur.dxf.defpoint.y + cur.dxf.defpoint4.y) / 2)
            ok = math.dist(c, (r.x, r.y)) <= TOL
        else:
            ok = math.dist(_xy(cur.dxf.get(attrs[slot])), (r.x, r.y)) <= TOL
        if not ok:
            new_refs.pop(slot)
    set_refs(cur, new_refs)
    return cur
