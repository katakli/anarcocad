"""Ölçü kopukluğu (DIMBREAK) ve kırık yarıçap ölçüsü (DIMJOGGED).

DIMBREAK: ölçü ve uzantı çizgileri, kestikleri nesnelerin olduğu yerde boşluk bırakılarak bölünür.
Ayar ölçünün XDATA'sında durur ({gap, handles}); ölçü her yeniden çizildiğinde (tutamaç, ilişkili güncelleme, DSP)
reapply() bloğu yeniden böler. Otomatik kipte kopuklar, komut anında ölçüyü kesen nesnelere bağlanır;
sonradan çizilen yeni bir nesne için DIMBREAK yeniden çalıştırılır.

DIMJOGGED: çok büyük yarıçaplı yayların ölçüsü. Gerçek LARGE_RADIAL_DIMENSION varlığı üretilir (AutoCAD kendi
kuralıyla yeniden çizer); görünüşü (geometri bloğu) burada kurulur: ok yay üstünde, ölçü çizgisi yapay merkeze
zikzakla bağlanır, yazı 'R…'."""
import json
import math

from ezdxf.entities.dimstyleoverride import DimStyleOverride
from ezdxf.math import Vec3

from . import tools
from .modify import ModifyTool
from .tools import Tool

APPID = "ANARCOCAD_DIMBREAK"
BREAKABLE = ("DIMENSION", "ARC_DIMENSION")


# ---- kopukluk ----
def get_break(d):
    if not d.has_xdata(APPID):
        return None
    try:
        return json.loads("".join(v for c, v in d.get_xdata(APPID) if c == 1000))
    except (ValueError, TypeError):
        return None


def set_break(d, info):
    doc = d.doc
    if doc is not None and APPID not in doc.appids:
        doc.appids.new(APPID)
    if info is None:
        if d.has_xdata(APPID):
            d.discard_xdata(APPID)
        return
    s = json.dumps(info)
    d.set_xdata(APPID, [(1000, s[i:i + 250]) for i in range(0, len(s), 250)])


def default_gap(d):
    try:
        o = DimStyleOverride(d)
        return float(o.get("dimasz", 2.5) or 2.5) * float(o.get("dimscale", 1) or 1)
    except Exception:
        return 2.5


def _seg_params(a, b, c, e):
    """a-b doğru parçasının c-e ile kesiştiği a-b parametresi (0..1) ya da None."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = e[0] - c[0], e[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-14:
        return None
    qx, qy = c[0] - a[0], c[1] - a[1]
    t = (qx * sy - qy * sx) / den
    u = (qx * ry - qy * rx) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return t
    return None


def cut_params(a, b, cutters):
    out = []
    for pl in cutters:
        for i in range(len(pl) - 1):
            t = _seg_params(a, b, pl[i], pl[i + 1])
            if t is not None:
                out.append(t)
    return sorted(out)


def _pieces(a, b, ts, gap):
    L = math.dist(a, b)
    if L < 1e-12 or not ts:
        return [(a, b)]
    h = gap / 2.0 / L
    spans, lo = [], 0.0
    for t in ts:
        if t - h > lo:
            spans.append((lo, t - h))
        lo = max(lo, t + h)
    if lo < 1.0:
        spans.append((lo, 1.0))
    P = lambda t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    return [(P(s), P(e)) for s, e in spans if (e - s) * L > 1e-9]


def cutter_lines(doc, handles, skip=()):
    from .geometry import compute_geo
    out = []
    for h in handles:
        e = doc.entitydb.get(h)
        if e is None or not e.is_alive or h in skip:
            continue
        g = compute_geo(e)
        if g is not None:
            out.extend(pl for pl in g.lines if len(pl) >= 2)
    return out


def break_block(d, cutters, gap):
    """Ölçünün (yeni çizilmiş, dünya koordinatlı) geometri bloğundaki çizgileri böler. Bölünen çizgi sayısı."""
    blk = d.doc.blocks.get(d.dxf.get("geometry", "")) if d.doc else None
    if blk is None:
        return 0
    n = 0
    for e in list(blk):
        if e.dxftype() != "LINE":
            continue
        a, b = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if math.dist(a, b) < 1.5 * gap:                    # eğik ok çizgisi gibi kısa parçalar bölünmez
            continue
        ts = [t for t in cut_params(a, b, cutters) if 1e-6 < t < 1 - 1e-6]
        if not ts:
            continue
        for p, q in _pieces(a, b, ts, gap):
            c = e.copy()
            c.dxf.start, c.dxf.end = Vec3(p[0], p[1], 0), Vec3(q[0], q[1], 0)
            blk.add_entity(c)
        blk.delete_entity(e)
        n += 1
    return n


def reapply(new, orig=None):
    """Ölçü yeniden çizildikten sonra çağrılır: kopukluk ayarı varsa bloğu yeniden böler."""
    info = get_break(new)
    if not info or new.doc is None:
        return
    skip = {new.dxf.get("handle")} | ({orig.dxf.get("handle")} if orig is not None else set())
    break_block(new, cutter_lines(new.doc, info.get("handles", []), skip), info.get("gap") or default_gap(new))


def _dim_world_lines(d):
    out = []
    if d.dxf.get("handle") is None:                          # çizime eklenmemiş, yeni çizilmiş kopya: blok dünya koordinatlı
        blk = d.doc.blocks.get(d.dxf.get("geometry", ""))
        return [((v.dxf.start.x, v.dxf.start.y), (v.dxf.end.x, v.dxf.end.y)) for v in (blk or []) if v.dxftype() == "LINE"]
    for v in d.virtual_entities():
        if v.dxftype() == "LINE":
            out.append(((v.dxf.start.x, v.dxf.start.y), (v.dxf.end.x, v.dxf.end.y)))
    return out


def crossing_handles(ed, d, skip=None):
    """Ölçünün çizgilerini şu an kesen nesnelerin tanıtıcıları (otomatik kip). Kopukluğu olan ölçüde boşluklar kesişimi
    gizleyeceğinden kopuksuz yeniden çizilmiş hali üzerinden bakılır. skip: ayrıca dışlanacak nesne."""
    from .geometry import compute_geo
    if get_break(d):
        tmp = rebuilt(d, None)
        lines = _dim_world_lines(tmp)
        _drop_block(tmp)
        skip = d
    else:
        lines = _dim_world_lines(d)
    if not lines:
        return []
    xs = [p[0] for ln in lines for p in ln]
    ys = [p[1] for ln in lines for p in ln]
    rect = (min(xs), min(ys), max(xs), max(ys))
    try:
        ed.ensure_index()
        cands = list(ed.index.query(rect))                 # (nesne, Geo) çiftleri
    except Exception:
        cands = [(e, None) for e in ed.space]
    out = []
    for e, g in cands:
        if e is d or e is skip or not e.is_alive or e.dxftype() in BREAKABLE + ("LARGE_RADIAL_DIMENSION", "TEXT", "MTEXT") or e.dxf.get("invisible", 0):
            continue
        g = g or compute_geo(e)
        if g is None:
            continue
        if any(cut_params(a, b, [pl]) for a, b in lines for pl in g.lines if len(pl) >= 2):
            out.append(e.dxf.handle)
    return out


def rebuilt(d, info):
    """Ölçünün yeniden çizilmiş, kopukluğu uygulanmış kopyası (info None: kopukluk kaldırılır)."""
    n = d.copy()
    DimStyleOverride(n).render()
    n.virtual_block_content = None
    set_break(n, info)
    if info:
        break_block(n, cutter_lines(d.doc, info["handles"], {d.dxf.handle}), info["gap"])
    return n


def regen_breaks(ed):
    """REGEN: kopukluklu ölçüleri güncel duruma göre yeniden keser (otomatik kipte kesen nesneler yeniden bulunur).
    Değişen ölçü sayısını döndürür; değişiklik tek geri alınabilir işlemdir."""
    olds, news = [], []
    for d in list(ed.space):
        if d.dxftype() not in BREAKABLE or not d.is_alive:
            continue
        info = get_break(d)
        if not info:
            continue
        hs = crossing_handles(ed, d) if info.get("auto") else [h for h in info.get("handles", []) if d.doc.entitydb.get(h) is not None]
        new_info = dict(info, handles=hs)
        try:
            n = rebuilt(d, new_info)
        except Exception:
            continue
        if _block_sig(n) == _block_sig(d) and new_info == info:
            _drop_block(n)                                    # değişmedi: geçici çizimin bloğu kalmasın
            continue
        olds.append(d)
        news.append(n)
    if olds:
        ed.replace(olds, news, select_new=False)
    return len(olds)


def _drop_block(n):
    """Çizime eklenmeyen geçici ölçü kopyasının anonim bloğunu siler."""
    name = n.dxf.get("geometry", "")
    try:
        if name and n.doc is not None and name in n.doc.blocks:
            n.doc.blocks.delete_block(name, safe=False)
    except Exception:
        pass


def _block_sig(d):
    blk = d.doc.blocks.get(d.dxf.get("geometry", "")) if d.doc else None
    if blk is None:
        return None
    return sorted((round(e.dxf.start.x, 9), round(e.dxf.start.y, 9), round(e.dxf.end.x, 9), round(e.dxf.end.y, 9)) for e in blk if e.dxftype() == "LINE")


class DimBreakTool(ModifyTool):
    NAME = "ÖLÇÜ KOPUKLUĞU"

    def __init__(self, ed):
        super().__init__(ed)
        self.picked = []
        self.gap = None

    def ready(self):
        self.sel = [e for e in self.sel if e.dxftype() in BREAKABLE]
        if not self.sel:
            self.ed.message.emit("Kesilecek ölçü seçin (doğrusal, hizalı, açı, yay boyu).")
            self.ed.end_tool()

    def stage_prompt(self):
        g = f" boşluk {self.gap:g}" if self.gap else ""
        if self.picked:
            return f"DIMBREAK  Kesen nesne ekleyin ({len(self.picked)} seçili), bitirmek için Enter:"
        return f"DIMBREAK  Kesen nesneyi tıklayın ya da [O]tomatik/[K]aldır/sayı: boşluk{g} <O>:"

    def on_text(self, text):
        if self.stage != 1:
            return super().on_text(text)
        t = text.strip().upper()
        if t in ("K", "KALDIR", "R", "REMOVE"):
            return self._apply(None)
        if t in ("O", "OTOMATIK", "OTOMATİK", "A", "AUTO"):
            return self._apply("auto")
        try:
            self.gap = max(float(t.replace(",", ".")), 0.0) or None
            self.ed.toolChanged.emit()
        except ValueError:
            self.ed.message.emit("O, K ya da boşluk için sayı yazın.")

    def on_enter(self):
        if self.stage != 1:
            return super().on_enter()
        self._apply(self.picked or "auto")

    def on_point(self, p):
        if self.stage != 1:
            return
        e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
        if e is None or e in self.sel:
            return
        if e.dxf.handle not in self.picked:
            self.picked.append(e.dxf.handle)
        self.ed.toolChanged.emit()

    def _apply(self, mode):
        ed = self.ed
        olds, news, total = [], [], 0
        for d in self.sel:
            if mode is None:
                info = None
            else:
                hs = crossing_handles(ed, d) if mode == "auto" else list(mode)
                info = {"gap": self.gap or default_gap(d), "handles": hs, "auto": mode == "auto"}
                total += len(hs)
            try:
                n = rebuilt(d, info)
            except Exception as ex:
                ed.message.emit(f"Ölçü yeniden çizilemedi: {ex}")
                continue
            olds.append(d)
            news.append(n)
        if olds:
            ed.replace(olds, news, select_new=False)
        ed.message.emit(f"{len(olds)} ölçüden kopukluk kaldırıldı." if mode is None else f"{len(olds)} ölçü {total} nesnede kesildi.")
        ed.end_tool()


# ---- kırık yarıçap ölçüsü ----
def _fmt(ed, v):
    from .dimension import style_and_override
    dec = max(int(getattr(ed.dim, "dec", 0) or 0), 0)
    lf = float(getattr(ed.dim, "lfac", 1.0) or 1.0)
    s = f"{v * lf:.{dec}f}"
    style, _ov = style_and_override(ed)
    ds = ed.cad.doc.dimstyles.get(style) if style in ed.cad.doc.dimstyles else None
    return s.replace(".", ",") if ds is not None and ds.dxf.get("dimdsep", 46) == 44 else s


def jog_geometry(center, radius, override, chord_dir_pt, jog, size):
    """Kırık ölçünün çizgileri: (ok ucu A, yön u, [çizgi parçaları], yazı noktası, yazı açısı)."""
    cx, cy = center
    ux, uy = chord_dir_pt[0] - cx, chord_dir_pt[1] - cy
    L = math.hypot(ux, uy) or 1.0
    ux, uy = ux / L, uy / L
    A = (cx + ux * radius, cy + uy * radius)
    # zikzak: yay doğrultusundaki J1 ile yapay merkezden aynı yönde çıkan doğrudaki J2 arasında 45°'lik kırık
    tj = (jog[0] - cx) * ux + (jog[1] - cy) * uy                     # jog noktasının yarıçap doğrultusundaki izdüşümü
    tj = min(max(tj, 0.0), radius - size)
    J1 = (cx + ux * tj, cy + uy * tj)
    to = (override[0] - cx) * ux + (override[1] - cy) * uy
    off = (override[0] - (cx + ux * to), override[1] - (cy + uy * to))  # yapay merkezin doğrultuya dik kayması
    k = math.hypot(*off)                                           # 45°: kırık, yanal kayma kadar geri gelir
    J2 = (J1[0] + off[0] - ux * k, J1[1] + off[1] - uy * k)
    segs = [(A, J1), (J1, J2), (J2, override)]
    ang = math.degrees(math.atan2(uy, ux))
    if ang > 90 or ang <= -90:                                       # yazı ters okunmasın
        ang += 180
    mid = ((A[0] + J1[0]) / 2, (A[1] + J1[1]) / 2)
    return A, (ux, uy), [s for s in segs if math.dist(*s) > 1e-9], mid, ang


def make_jogged(ed, sp, attribs, center, radius, override, chord_dir_pt, jog):
    doc = ed.cad.doc
    style, ov = __import__("cadapp.dimension", fromlist=["x"]).style_and_override(ed)
    h = float(ov.get("dimtxt") or ed.dim.text_h)
    asz = float(ov.get("dimasz") or h)
    gap = float(ov.get("dimgap") or h * 0.3)
    A, (ux, uy), segs, mid, ang = jog_geometry(center, radius, override, chord_dir_pt, jog, asz * 1.5)
    blk = doc.blocks.new_anonymous_block(type_char="D")
    da = {"layer": "0", "color": 0}
    for p, q in segs:
        blk.add_line(p, q, dxfattribs=da)
    w = asz / 3.0                                                   # ok: yay üstündeki uç, dolu üçgen
    b = (A[0] - ux * asz, A[1] - uy * asz)
    blk.add_solid([A, (b[0] - uy * w / 2, b[1] + ux * w / 2), (b[0] + uy * w / 2, b[1] - ux * w / 2)], dxfattribs=da)
    nx, ny = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
    tp = (mid[0] + nx * (gap + h * 0.75), mid[1] + ny * (gap + h * 0.75))
    txt = "R" + _fmt(ed, radius)
    blk.add_text(txt, height=h, rotation=ang, dxfattribs=dict(da, style=doc.dimstyles.get(style).dxf.get("dimtxsty", "Standard") if style in doc.dimstyles else "Standard")).set_placement(tp, align=__import__("ezdxf.enums", fromlist=["x"]).TextEntityAlignment.MIDDLE_CENTER)
    a = dict(attribs)
    a.update({"defpoint": Vec3(*center, 0), "chord_point": Vec3(*A, 0), "override_center": Vec3(*override, 0), "jog_point": Vec3(*jog, 0),
              "text_midpoint": Vec3(*tp, 0), "geometry": blk.name, "dimstyle": style, "dimtype": 9 | 32, "actual_measurement": float(radius),
              "unknown2": math.radians(45)})
    return sp.new_entity("LARGE_RADIAL_DIMENSION", a)


class DimJoggedTool(Tool):
    NAME = "KIRIK YARIÇAP"

    def __init__(self, ed):
        super().__init__(ed)
        self.circ = None
        self.pts = []

    def prompt(self):
        return ["DIMJOGGED  Yay ya da çember seçin:", "DIMJOGGED  Yapay merkez noktası:",
                "DIMJOGGED  Ölçü çizgisinin yeri:", "DIMJOGGED  Kırık yeri:"][min(len(self.pts) + (self.circ is not None), 3)]

    def on_point(self, p):
        ed = self.ed
        if self.circ is None:
            e = ed.pick(p, 8.0 / max(ed.scale, 1e-12))
            if e is None or e.dxftype() not in ("ARC", "CIRCLE"):
                ed.message.emit("Yay ya da çember seçin.")
                return
            self.circ = ((e.dxf.center.x, e.dxf.center.y), e.dxf.radius)
            ed.toolChanged.emit()
            return
        self.pts.append(tuple(p))
        if len(self.pts) < 3:
            ed.toolChanged.emit()
            return
        (c, r), (o, dpt, j) = self.circ, self.pts
        made = ed.add_entities(lambda sp, at: [make_jogged(ed, sp, at, c, r, o, dpt, j)])
        ed.message.emit(f"Kırık yarıçap ölçüsü: R{_fmt(ed, r)}" if made else "Ölçü eklenemedi.")
        ed.end_tool()

    def preview(self, cur):
        if self.circ is None:
            return []
        (c, r) = self.circ
        if len(self.pts) == 0:
            return [[c, cur]]
        o = self.pts[0]
        dpt = self.pts[1] if len(self.pts) > 1 else cur
        j = cur if len(self.pts) > 1 else ((c[0] + dpt[0]) / 2, (c[1] + dpt[1]) / 2)
        _A, _u, segs, _m, _a = jog_geometry(c, r, o, dpt, j, max(self.ed.dim.text_h, 1e-9) * 1.5)
        return [[p, q] for p, q in segs]


tools.TOOLS.update({"dimbreak": DimBreakTool, "dimjogged": DimJoggedTool})
