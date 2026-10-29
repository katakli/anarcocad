"""Ek değiştirme araçları: köşe yuvarla (fillet), pah (chamfer), dizi (array), kopar (break), birleştir (join), özellik aktar (matchprop)."""
import math

from ezdxf.entities import Arc, Line, LWPolyline
from ezdxf.math import Matrix44, Vec3

from . import props, tools
from .modify import EPS, ModifyTool, mat_fn, xy
from .polyarc import Seg, segments, vertices
from .tools import Tool

TWO_PI = 2 * math.pi
_GEO = {"handle", "owner", "start", "end", "center", "radius", "start_angle", "end_angle", "extrusion"}


def _attrs(e):
    return {k: v for k, v in e.dxf.all_existing_dxf_attribs().items() if k not in _GEO}


def new_line(like, a, b):
    return Line.new(dxfattribs={**_attrs(like), "start": Vec3(a[0], a[1], 0), "end": Vec3(b[0], b[1], 0)}, doc=like.doc)


def new_arc(like, c, r, a0, a1):
    """a0, a1: radyan."""
    return Arc.new(dxfattribs={**_attrs(like), "center": Vec3(c[0], c[1], 0), "radius": r,
                               "start_angle": math.degrees(a0) % 360, "end_angle": math.degrees(a1) % 360}, doc=like.doc)


def _unit(v):
    L = math.hypot(*v)
    return (v[0] / L, v[1] / L)


def _tol(ed):
    return 8.0 / max(ed.scale, 1e-12)


# ---- köşe yuvarla / pah ----
class CornerTool(Tool):
    """İki doğrunun köşesini düzenler. Birinci ve ikinci doğru tıklanır."""

    def __init__(self, ed):
        super().__init__(ed)
        self.first = None

    def begin(self):
        sel = [e for e in self.ed.selection if e.is_alive and e.dxftype() == "LINE"]
        if len(sel) == 2 and len(self.ed.selection) == 2:     # önceden seçilmiş iki doğru: köşe doğrudan düzenlenir
            e1, e2 = sel
            g = None
            for far in ((e1, e2),):
                P = self._cross(e1, e2)
                if P is None:
                    self.ed.message.emit("Doğrular paralel; köşe oluşturulamaz.")
                    self.ed.end_tool()
                    return
                far1 = max((xy(e1.dxf.start), xy(e1.dxf.end)), key=lambda q: math.dist(q, P))
                far2 = max((xy(e2.dxf.start), xy(e2.dxf.end)), key=lambda q: math.dist(q, P))
                res = self.corner(e1, far1, e2, far2)
            if res is not None:
                self.ed.replace(res[0], res[1], select_new=False)
            self.ed.end_tool()

    @staticmethod
    def _cross(e1, e2):
        a1, b1, a2, b2 = xy(e1.dxf.start), xy(e1.dxf.end), xy(e2.dxf.start), xy(e2.dxf.end)
        r = (b1[0] - a1[0], b1[1] - a1[1]); s = (b2[0] - a2[0], b2[1] - a2[1])
        den = r[0] * s[1] - r[1] * s[0]
        if abs(den) < 1e-12 * max(1.0, math.hypot(*r) * math.hypot(*s)):
            return None
        t = ((a2[0] - a1[0]) * s[1] - (a2[1] - a1[1]) * s[0]) / den
        return (a1[0] + t * r[0], a1[1] + t * r[1])

    def on_text(self, text):
        if not self.first and self.set_params(text):
            return
        super().on_text(text)

    def pick_line(self, p):
        e = self.ed.pick(p, _tol(self.ed))
        if e is None or e.dxftype() != "LINE":
            self.ed.message.emit("Doğru (LINE) seçilmeli.")
            return None
        return e

    def on_point(self, p):
        e = self.pick_line(p)
        if e is None:
            return
        if self.first is None:
            self.first = (e, p)
            self.ed.set_selection([e])
            self.ed.toolChanged.emit()
            return
        if e is self.first[0]:
            self.ed.message.emit("İki farklı doğru seçin.")
            return
        (e1, c1), (e2, c2) = self.first, (e, p)
        res = self.corner(e1, c1, e2, c2)
        if res is None:
            self.first = None
            self.ed.clear_selection()
            self.ed.toolChanged.emit()
            return
        olds, news = res
        self.ed.replace(olds, news, select_new=False)
        self.ed.end_tool()

    @staticmethod
    def geometry(e1, c1, e2, c2):
        """(P, d1, far1, d2, far2): kesişim, kalan taraf yönleri ve uzak uçlar; yoksa None."""
        a1, b1, a2, b2 = xy(e1.dxf.start), xy(e1.dxf.end), xy(e2.dxf.start), xy(e2.dxf.end)
        r = (b1[0] - a1[0], b1[1] - a1[1]); s = (b2[0] - a2[0], b2[1] - a2[1])
        den = r[0] * s[1] - r[1] * s[0]
        if abs(den) < 1e-12 * max(1.0, math.hypot(*r) * math.hypot(*s)):
            return None
        t = ((a2[0] - a1[0]) * s[1] - (a2[1] - a1[1]) * s[0]) / den
        P = (a1[0] + t * r[0], a1[1] + t * r[1])
        out = []
        for a, b, c in ((a1, b1, c1), (a2, b2, c2)):
            u = _unit((b[0] - a[0], b[1] - a[1]))
            side = (c[0] - P[0]) * u[0] + (c[1] - P[1]) * u[1]
            if abs(side) < 1e-9:
                side = max((a[0] - P[0]) * u[0] + (a[1] - P[1]) * u[1], (b[0] - P[0]) * u[0] + (b[1] - P[1]) * u[1], key=abs)
            d = u if side > 0 else (-u[0], -u[1])
            far = max((a, b), key=lambda q: (q[0] - P[0]) * d[0] + (q[1] - P[1]) * d[1])
            out += [d, far]
        return (P, *out)

    def corner(self, e1, c1, e2, c2):
        g = self.geometry(e1, c1, e2, c2)
        if g is None:
            self.ed.message.emit("Doğrular paralel; köşe oluşturulamaz.")
            return None
        return self.build(e1, e2, *g)


class FilletTool(CornerTool):
    NAME = "KÖŞE YUVARLA"

    def prompt(self):
        r = self.ed.fillet_r
        return f"KÖŞE YUVARLA  Yarıçap={r:g}  " + ("İkinci doğruyu seçin:" if self.first else "Birinci doğruyu seçin (yarıçap için sayı yazın):")

    def on_number(self, v):
        if self.first or v < 0:
            return False
        self.ed.fillet_r = v
        self.ed.message.emit(f"Yarıçap: {v:g}")
        self.ed.toolChanged.emit()
        return True

    def set_params(self, text):
        return False

    def build(self, e1, e2, P, d1, far1, d2, far2):
        r = self.ed.fillet_r
        dot = max(-1.0, min(1.0, d1[0] * d2[0] + d1[1] * d2[1]))
        th = math.acos(dot)
        if th < 1e-6 or th > math.pi - 1e-6:
            self.ed.message.emit("Doğrular aynı doğrultuda; köşe oluşturulamaz.")
            return None
        t = r / math.tan(th / 2) if r > 0 else 0.0
        for d, far in ((d1, far1), (d2, far2)):
            if (far[0] - P[0]) * d[0] + (far[1] - P[1]) * d[1] < t - 1e-9:
                self.ed.message.emit("Doğrular yarıçap için fazla kısa.")
                return None
        T1, T2 = (P[0] + d1[0] * t, P[1] + d1[1] * t), (P[0] + d2[0] * t, P[1] + d2[1] * t)
        news = [new_line(e1, T1, far1), new_line(e2, T2, far2)]
        if r > 0:
            bis = _unit((d1[0] + d2[0], d1[1] + d2[1]))
            k = r / math.sin(th / 2)
            C = (P[0] + bis[0] * k, P[1] + bis[1] * k)
            a1, a2 = math.atan2(T1[1] - C[1], T1[0] - C[0]), math.atan2(T2[1] - C[1], T2[0] - C[0])
            cross = (T1[0] - C[0]) * (T2[1] - C[1]) - (T1[1] - C[1]) * (T2[0] - C[0])
            news.append(new_arc(e1, C, r, *((a1, a2) if cross > 0 else (a2, a1))))
        return [e1, e2], news


class ChamferTool(CornerTool):
    NAME = "PAH"

    def prompt(self):
        d1, d2 = self.ed.chamfer
        return f"PAH  Mesafe={d1:g}, {d2:g}  " + ("İkinci doğruyu seçin:" if self.first else "Birinci doğruyu seçin (mesafe: tek sayı ya da D3,2):")

    def on_number(self, v):
        if self.first or v < 0:
            return False
        self.ed.chamfer = (v, v)
        self.ed.message.emit(f"Pah mesafeleri: {v:g}, {v:g}")
        self.ed.toolChanged.emit()
        return True

    def set_params(self, text):
        t = text.replace(" ", "")
        if not t[:1] in ("d", "D"):                       # 'd3,2': iki mesafe (virgüllü yazı nokta olarak da okunabilir)
            return False
        try:
            parts = [float(x) for x in t[1:].split(",")]
        except ValueError:
            return False
        if len(parts) not in (1, 2) or any(v < 0 for v in parts):
            return False
        self.ed.chamfer = (parts[0], parts[-1])
        self.ed.message.emit(f"Pah mesafeleri: {parts[0]:g}, {parts[-1]:g}")
        self.ed.toolChanged.emit()
        return True

    def build(self, e1, e2, P, d1, far1, d2, far2):
        t1, t2 = self.ed.chamfer
        for d, far, t in ((d1, far1, t1), (d2, far2, t2)):
            if (far[0] - P[0]) * d[0] + (far[1] - P[1]) * d[1] < t - 1e-9:
                self.ed.message.emit("Doğrular pah mesafesi için fazla kısa.")
                return None
        T1, T2 = (P[0] + d1[0] * t1, P[1] + d1[1] * t1), (P[0] + d2[0] * t2, P[1] + d2[1] * t2)
        news = [new_line(e1, T1, far1), new_line(e2, T2, far2)]
        if math.dist(T1, T2) > EPS:
            news.append(new_line(e1, T1, T2))
        return [e1, e2], news


# ---- dizi ----
class ArrayTool(ModifyTool):
    NAME = "DİZİ"

    def __init__(self, ed):
        super().__init__(ed)
        self.mode, self.vals, self.step = None, {}, 0

    RECT = (("rows", "Satır sayısı", 3, int), ("cols", "Sütun sayısı", 3, int),
            ("dy", "Satır aralığı (Y, eksi: aşağı)", None, float), ("dx", "Sütun aralığı (X, eksi: sola)", None, float))
    POLAR = (("center", "Merkez noktası", None, "pt"), ("n", "Eleman sayısı (ilk nesne dahil)", 6, int),
             ("fill", "Dolgu açısı (derece, +: saat yönünün tersi)", 360.0, float), ("rot", "Elemanlar döndürülsün mü? (E/H)", "E", str))

    def steps(self):
        return self.RECT if self.mode == "R" else self.POLAR

    def stage_prompt(self):
        if self.mode is None:
            return "DİZİ  Tür [R: dikdörtgen / P: dairesel]:"
        key, label, default, kind = self.steps()[self.step]
        return f"DİZİ  {label}" + (f" <{default:g}>:" if isinstance(default, (int, float)) else f" <{default}>:" if default else ":")

    def on_text(self, text):
        t = text.strip()
        if self.stage == 0:
            return super().on_text(text)
        if self.mode is None:
            u = t.upper()
            if u in ("R", "D", "DIKDORTGEN"):
                self.mode = "R"
            elif u in ("P", "DAIRESEL", "DAİRESEL"):
                self.mode = "P"
            else:
                self.ed.message.emit("R (dikdörtgen) ya da P (dairesel) yazın.")
                return
            self.ed.toolChanged.emit()
            return
        key, label, default, kind = self.steps()[self.step]
        if kind == "pt":
            return super().on_text(text)
        if not t and default is not None:
            self.accept(key, default)
            return
        try:
            v = str(t).upper()[:1] if kind is str else kind(float(t)) if kind is int else float(t)
        except ValueError:
            self.ed.message.emit(f"Anlaşılmadı: {text}")
            return
        if kind is int and v < 1:
            self.ed.message.emit("En az 1 olmalı.")
            return
        self.accept(key, v)

    def on_enter(self):
        if self.stage == 0 or self.mode is None:
            return super().on_enter()
        key, label, default, kind = self.steps()[self.step]
        if default is None:
            self.ed.message.emit("Bir değer girin.")
            return
        self.accept(key, default)

    def on_point(self, p):
        if self.stage >= 1 and self.mode == "P" and self.steps()[self.step][3] == "pt":
            self.accept("center", p)

    def accept(self, key, v):
        self.vals[key] = v
        self.step += 1
        if self.step >= len(self.steps()):
            self.apply()
        else:
            self.ed.toolChanged.emit()

    def last(self):
        return None

    def apply(self):
        v, news = self.vals, []
        if self.mode == "R":
            for r in range(v["rows"]):
                for c in range(v["cols"]):
                    if r or c:
                        m = Matrix44.translate(c * v["dx"], r * v["dy"], 0)
                        news += [self.ed.transformed(e, m) for e in self.sel]
        else:
            n, fill, (cx, cy) = v["n"], v["fill"], v["center"]
            if n < 2:
                self.ed.message.emit("Eleman sayısı en az 2 olmalı.")
                self.ed.end_tool()
                return
            full = abs(abs(fill) - 360.0) < 1e-9
            step = fill / n if full else fill / (n - 1)
            boxes = [self.ed.index.geo[id(e)][1].bbox for e in self.sel if id(e) in self.ed.index.geo]
            bx, by = (sum(b[0] + b[2] for b in boxes) / (2 * len(boxes)), sum(b[1] + b[3] for b in boxes) / (2 * len(boxes))) if boxes else (cx, cy)
            for k in range(1, n):
                a = math.radians(step * k)
                rot = Matrix44.chain(Matrix44.translate(-cx, -cy, 0), Matrix44.z_rotate(a), Matrix44.translate(cx, cy, 0))
                if v["rot"] == "E":
                    m = rot
                else:                                         # elemanlar dönmeden yer değiştirir
                    q = mat_fn(rot)((bx, by))
                    m = Matrix44.translate(q[0] - bx, q[1] - by, 0)
                news += [self.ed.transformed(e, m) for e in self.sel]
        if news:
            self.ed.replace([], news, select_new=False)
            self.ed.message.emit(f"{len(news)} nesne oluşturuldu.")
        self.ed.end_tool()

    def preview(self, cur):
        return []


# ---- kopar ----
class BreakTool(Tool):
    NAME = "KOPAR"

    def __init__(self, ed):
        super().__init__(ed)
        self.target = None

    def prompt(self):
        return "KOPAR  İkinci kopma noktası (Enter: tek noktada kopar):" if self.target else "KOPAR  Nesneyi kopma başlangıç noktasından seçin:"

    def on_point(self, p):
        if self.target is None:
            e = self.ed.pick(p, _tol(self.ed))
            if e is None:
                self.ed.message.emit("Nesne bulunamadı.")
                return
            if e.dxftype() not in ("LINE", "ARC", "CIRCLE"):
                self.ed.message.emit("Yalnız doğru, yay ve daire koparılır (polilin için önce parçala).")
                return
            self.target, self.pts = e, [p]
            self.ed.set_selection([e])
            self.ed.toolChanged.emit()
        else:
            self.apply(self.pts[0], p)

    def on_enter(self):
        if self.target is not None:
            self.apply(self.pts[0], self.pts[0])
        else:
            self.ed.end_tool()

    def apply(self, p1, p2):
        e = self.target
        news = self.pieces(e, p1, p2)
        if news is None:
            return
        self.ed.replace([e], news, select_new=False)
        self.ed.clear_selection()
        self.ed.end_tool()

    def pieces(self, e, p1, p2):
        t = e.dxftype()
        if t == "LINE":
            a, b = xy(e.dxf.start), xy(e.dxf.end)
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy or 1.0
            u1, u2 = sorted(max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2)) for p in (p1, p2))
            pt = lambda u: (a[0] + dx * u, a[1] + dy * u)
            out = []
            if u1 > 1e-9:
                out.append(new_line(e, a, pt(u1)))
            if u2 < 1 - 1e-9:
                out.append(new_line(e, pt(u2), b))
            if not out:
                self.ed.message.emit("Nesnenin tamamı koparılamaz; Sil kullanın.")
                return None
            return out
        c, r = xy(e.dxf.center), e.dxf.radius
        ang = lambda p: math.atan2(p[1] - c[1], p[0] - c[0])
        if t == "CIRCLE":
            if math.dist(p1, p2) < 1e-9:
                self.ed.message.emit("Daire tek noktada koparılamaz; iki nokta seçin.")
                return None
            return [new_arc(e, c, r, ang(p2), ang(p1))]
        a0 = math.radians(e.dxf.start_angle)
        sweep = (math.radians(e.dxf.end_angle) - a0) % TWO_PI or TWO_PI
        u = sorted(min(sweep, (ang(p) - a0) % TWO_PI) for p in (p1, p2))
        out = []
        if u[0] > 1e-9:
            out.append(new_arc(e, c, r, a0, a0 + u[0]))
        if u[1] < sweep - 1e-9:
            out.append(new_arc(e, c, r, a0 + u[1], a0 + sweep))
        if not out:
            self.ed.message.emit("Nesnenin tamamı koparılamaz; Sil kullanın.")
            return None
        return out


# ---- birleştir ----
def _segs_of(e):
    t = e.dxftype()
    if t == "LINE":
        return [Seg(xy(e.dxf.start), xy(e.dxf.end))]
    if t == "ARC":
        c, r = xy(e.dxf.center), e.dxf.radius
        a0 = math.radians(e.dxf.start_angle)
        sweep = (math.radians(e.dxf.end_angle) - a0) % TWO_PI or TWO_PI
        pa = (c[0] + r * math.cos(a0), c[1] + r * math.sin(a0))
        pb = (c[0] + r * math.cos(a0 + sweep), c[1] + r * math.sin(a0 + sweep))
        return [Seg(pa, pb, math.tan(sweep / 4))]
    if t == "LWPOLYLINE" and not e.closed:
        return segments(e)
    return None


def _flip(s):
    return Seg(s.b, s.a, -s.bulge)


class JoinTool(ModifyTool):
    NAME = "BİRLEŞTİR"

    def ready(self):
        pool, srcs, skipped = [], [], 0
        for e in self.sel:
            sg = _segs_of(e)
            if sg is None:
                skipped += 1
                continue
            pool.append((e, sg))
        tol = 1e-4
        used, olds, news = set(), [], []
        for i, (e0, sg0) in enumerate(pool):
            if i in used:
                continue
            used.add(i)
            chain, members = list(sg0), [e0]
            grew = True
            while grew:
                grew = False
                for j, (e, sg) in enumerate(pool):
                    if j in used:
                        continue
                    head, tail = chain[0].a, chain[-1].b
                    if math.dist(tail, sg[0].a) < tol:
                        chain += sg
                    elif math.dist(tail, sg[-1].b) < tol:
                        chain += [_flip(s) for s in reversed(sg)]
                    elif math.dist(head, sg[-1].b) < tol:
                        chain = sg + chain
                    elif math.dist(head, sg[0].a) < tol:
                        chain = [_flip(s) for s in reversed(sg)] + chain
                    else:
                        continue
                    used.add(j); members.append(e); grew = True
            if len(members) < 2:
                continue
            res = self.make(members[0], chain)
            olds += members
            news.append(res)
        if news:
            self.ed.replace(olds, news)
            self.ed.message.emit(f"{len(olds)} nesne {len(news)} nesneye birleştirildi." + (f" {skipped} nesne birleştirilemez." if skipped else ""))
        else:
            self.ed.message.emit("Uç uca birleşen nesne bulunamadı.")
        self.ed.end_tool()

    @staticmethod
    def make(like, chain):
        if all(not s.is_arc for s in chain):                   # hepsi doğru ve aynı doğrultuda → tek doğru
            a, b = chain[0].a, chain[-1].b
            ux, uy = _unit((b[0] - a[0], b[1] - a[1])) if math.dist(a, b) > EPS else (1, 0)
            if all(abs((s.b[0] - a[0]) * uy - (s.b[1] - a[1]) * ux) < 1e-6 and abs((s.a[0] - a[0]) * uy - (s.a[1] - a[1]) * ux) < 1e-6 for s in chain):
                return new_line(like, a, b)
        closed = math.dist(chain[0].a, chain[-1].b) < 1e-4
        pl = LWPolyline.new(dxfattribs=_attrs(like) if like.dxftype() == "LWPOLYLINE" else _attrs(like), doc=like.doc)
        pl.set_points(vertices(chain, closed), format="xyb")
        pl.closed = closed
        return pl


# ---- özellik aktar ----
class MatchTool(Tool):
    NAME = "ÖZELLİK AKTAR"

    def __init__(self, ed):
        super().__init__(ed)
        self.src = None
        self.dests = [e for e in ed.selection if e.is_alive]      # önceden seçilenler hedef olur; kaynak tıklanır

    def apply_to(self, e):
        n = e.copy()
        s = self.src.dxf
        n.dxf.layer = s.get("layer", "0")
        props.set_color(n.dxf, props.entity_color(self.src))
        n.dxf.linetype = s.get("linetype", props.BYLAYER)
        n.dxf.lineweight = s.get("lineweight", props.LW_BYLAYER)
        n.dxf.ltscale = s.get("ltscale", 1.0)
        return n

    def prompt(self):
        if self.dests and not self.src:
            return f"ÖZELLİK AKTAR  Kaynak nesneyi seçin ({len(self.dests)} seçili nesneye aktarılır):"
        return "ÖZELLİK AKTAR  Hedef nesneyi seçin (Enter: bitir):" if self.src else "ÖZELLİK AKTAR  Kaynak nesneyi seçin:"

    def on_point(self, p):
        e = self.ed.pick(p, _tol(self.ed))
        if e is None:
            self.ed.message.emit("Nesne bulunamadı.")
            return
        if self.src is None:
            self.src = e
            if self.dests:                                  # seçili hedeflere doğrudan uygula
                olds = [d for d in self.dests if d is not e]
                self.ed.replace(olds, [self.apply_to(d) for d in olds], select_new=False)
                self.ed.message.emit(f"{len(olds)} nesneye özellikler aktarıldı.")
                self.ed.end_tool()
                return
            self.ed.set_selection([e])
            self.ed.toolChanged.emit()
            return
        if e is self.src or not self.src.is_alive:
            return
        self.ed.replace([e], [self.apply_to(e)], select_new=False)
        self.ed.set_selection([self.src])


tools.TOOLS.update({"fillet": FilletTool, "chamfer": ChamferTool, "array": ArrayTool, "break": BreakTool,
                    "join": JoinTool, "matchprop": MatchTool})
