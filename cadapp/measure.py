"""Sorgu araçları: mesafe (DI), alan (AA), nesne bilgisi (LI), nokta koordinatı (ID) ve pencere yakınlaştırma (ZW)."""
import math

from . import tools
from .tools import Tool


def _fmt(v):
    return f"{v:.4f}".rstrip("0").rstrip(".") if abs(v) < 1e12 else f"{v:g}"


def poly_area(pts):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2


def poly_len(pts, closed):
    q = pts + pts[:1] if closed else pts
    return sum(math.dist(a, b) for a, b in zip(q, q[1:]))


class DistTool(Tool):
    NAME = "MESAFE"

    def prompt(self):
        return "MESAFE  İkinci nokta:" if self.pts else "MESAFE  Birinci nokta:"

    def on_point(self, p):
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
            return
        a = self.pts[0]
        dx, dy = p[0] - a[0], p[1] - a[1]
        self.ed.message.emit(f"Mesafe = {_fmt(math.hypot(dx, dy))}   Δx = {_fmt(dx)}   Δy = {_fmt(dy)}   Açı = {_fmt(math.degrees(math.atan2(dy, dx)) % 360)}°")
        self.ed.end_tool()

    def preview(self, cur):
        return [[self.pts[0], cur]] if self.pts else []


class IdTool(Tool):
    NAME = "KOORDİNAT"

    def prompt(self):
        return "KOORDİNAT  Noktaya tıklayın (Enter: bitir):"

    def on_point(self, p):
        self.ed.message.emit(f"X = {_fmt(p[0])}   Y = {_fmt(p[1])}")


class AreaTool(Tool):
    """Noktaları tıkla (Enter: kapat ve hesapla) ya da N yaz: kapalı nesneye tıkla."""
    NAME = "ALAN"

    def __init__(self, ed):
        super().__init__(ed)
        self.by_object = False

    def prompt(self):
        if self.by_object:
            return "ALAN  Kapalı nesneyi seçin (N: noktalarla moda dön):"
        n = len(self.pts)
        return "ALAN  İlk köşe (N: nesne seç modu):" if not n else f"ALAN  Sonraki köşe ({n} nokta, Enter: hesapla):"

    def on_text(self, text):
        if text.strip().upper() == "N":
            self.by_object, self.pts = not self.by_object, []
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def on_enter(self):
        if len(self.pts) >= 3:
            self.report(self.pts, True)
        self.ed.end_tool()

    def on_point(self, p):
        ed = self.ed
        if not self.by_object:
            self.pts.append(p)
            ed.toolChanged.emit()
            return
        e = ed.pick(p, 8.0 / max(ed.scale, 1e-12))
        if e is None:
            ed.message.emit("Nesne bulunamadı.")
            return
        t = e.dxftype()
        if t == "CIRCLE":
            r = e.dxf.radius
            ed.message.emit(f"Alan = {_fmt(math.pi * r * r)}   Çevre = {_fmt(2 * math.pi * r)}")
            return
        g = ed.index.geo.get(id(e))
        pts = list(g[1].lines[0]) if g and g[1].lines else []
        if len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-6 * max(1.0, g[1].bbox[2] - g[1].bbox[0]):
            self.report(pts[:-1], True)
        else:
            ed.message.emit("Kapalı bir nesne seçin (daire, kapalı polilin, dikdörtgen).")

    def report(self, pts, closed):
        self.ed.message.emit(f"Alan = {_fmt(poly_area(pts))}   Çevre = {_fmt(poly_len(pts, closed))}")

    def preview(self, cur):
        if self.by_object or not self.pts:
            return []
        return [self.pts + [cur, self.pts[0]]]


def describe(e):
    """Nesne için tek satır bilgi (komut satırına yazılır)."""
    t, d = e.dxftype(), e.dxf
    base = f"{t}  katman={d.get('layer', '0')}"
    try:
        if t == "LINE":
            a, b = d.start, d.end
            return f"{base}  ({_fmt(a.x)},{_fmt(a.y)})→({_fmt(b.x)},{_fmt(b.y)})  uzunluk={_fmt(math.dist((a.x, a.y), (b.x, b.y)))}  açı={_fmt(math.degrees(math.atan2(b.y - a.y, b.x - a.x)) % 360)}°"
        if t == "CIRCLE":
            return f"{base}  merkez=({_fmt(d.center.x)},{_fmt(d.center.y)})  r={_fmt(d.radius)}  çevre={_fmt(2 * math.pi * d.radius)}  alan={_fmt(math.pi * d.radius ** 2)}"
        if t == "ARC":
            sw = (d.end_angle - d.start_angle) % 360
            return f"{base}  merkez=({_fmt(d.center.x)},{_fmt(d.center.y)})  r={_fmt(d.radius)}  {_fmt(d.start_angle)}°→{_fmt(d.end_angle)}°  yay boyu={_fmt(math.radians(sw) * d.radius)}"
        if t == "LWPOLYLINE":
            from .polyarc import segments
            ln = sum((s.r * abs(s.sweep) if s.is_arc else math.dist(s.a, s.b)) for s in segments(e))
            pts = [(x, y) for x, y, *_ in e.get_points("xy")]
            extra = f"  alan={_fmt(poly_area(pts))}" if e.closed and not any(abs(b) > 1e-12 for *_, b in e.get_points("xyseb")) else ""
            return f"{base}  {len(pts)} köşe  {'kapalı' if e.closed else 'açık'}  uzunluk={_fmt(ln)}{extra}"
        if t in ("TEXT", "MTEXT"):
            txt = d.text if t == "TEXT" else e.plain_text()
            return f"{base}  “{txt[:40]}”  yükseklik={_fmt(d.height if t == 'TEXT' else d.char_height)}"
        if t == "INSERT":
            return f"{base}  blok={d.name}  konum=({_fmt(d.insert.x)},{_fmt(d.insert.y)})  ölçek={_fmt(d.get('xscale', 1))}  açı={_fmt(d.get('rotation', 0))}°"
        if t == "HATCH":
            return f"{base}  desen={d.pattern_name}  ölçek={_fmt(d.get('pattern_scale', 1))}  {len(e.paths)} yol"
        if t == "DIMENSION":
            return f"{base}  ölçü={_fmt(e.get_measurement()) if hasattr(e, 'get_measurement') else ''}"
        if t == "POINT":
            return f"{base}  ({_fmt(d.location.x)},{_fmt(d.location.y)})"
    except Exception:
        pass
    return base


class ListTool(Tool):
    NAME = "LİSTE"
    selecting = True

    def __init__(self, ed):
        super().__init__(ed)
        self.selecting = not ed.selection

    def begin(self):
        if self.ed.selection:
            self.on_enter()

    def prompt(self):
        return "LİSTE  Nesneleri seçin (Enter: tamam):"

    def on_enter(self):
        sel = [e for e in self.ed.selection if e.is_alive]
        if not sel:
            self.ed.message.emit("Nesne seçilmedi.")
        else:
            for e in sel[:30]:
                self.ed.message.emit(describe(e))
            if len(sel) > 30:
                self.ed.message.emit(f"… {len(sel) - 30} nesne daha")
        self.ed.end_tool()


class ZoomWindowTool(Tool):
    NAME = "YAKINLAŞTIR"

    def prompt(self):
        return "YAKINLAŞTIR  Pencerenin karşı köşesi:" if self.pts else "YAKINLAŞTIR  Pencerenin ilk köşesi:"

    def on_point(self, p):
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
            return
        a = self.pts[0]
        self.ed.end_tool()
        if abs(a[0] - p[0]) > 1e-12 and abs(a[1] - p[1]) > 1e-12:
            self.ed.zoomWindowRequested.emit(min(a[0], p[0]), min(a[1], p[1]), max(a[0], p[0]), max(a[1], p[1]))

    def preview(self, cur):
        if not self.pts:
            return []
        a = self.pts[0]
        return [[a, (cur[0], a[1]), cur, (a[0], cur[1]), a]]


tools.TOOLS.update({"dist": DistTool, "area": AreaTool, "id": IdTool, "list": ListTool, "zoomwin": ZoomWindowTool})
