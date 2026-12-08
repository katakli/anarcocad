"""Çizim araçları. Her araç noktaları sırayla toplar ve tamamlanınca ed.create(...) çağırır."""
import math


def circle3(a, b, c):
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-12:
        return None
    s = lambda p: p[0] * p[0] + p[1] * p[1]
    x = (s(a) * (b[1] - c[1]) + s(b) * (c[1] - a[1]) + s(c) * (a[1] - b[1])) / d
    y = (s(a) * (c[0] - b[0]) + s(b) * (a[0] - c[0]) + s(c) * (b[0] - a[0])) / d
    return (x, y), math.hypot(a[0] - x, a[1] - y)


def arc_pts(c, r, a0, a1, n=64):
    """a0 -> a1 saat yönünün tersine (radyan)."""
    sweep = (a1 - a0) % (2 * math.pi) or 2 * math.pi
    return [(c[0] + r * math.cos(a0 + sweep * i / n), c[1] + r * math.sin(a0 + sweep * i / n)) for i in range(n + 1)]


def arc_from3(a, b, c):
    """a, b, c noktalarından geçen yay: (merkez, r, başlangıç°, bitiş°) ya da None."""
    k = circle3(a, b, c)
    if not k:
        return None
    (cx, cy), r = k
    ang = lambda p: math.atan2(p[1] - cy, p[0] - cx)
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    s, e = (ang(a), ang(c)) if cross > 0 else (ang(c), ang(a))
    return (cx, cy), r, math.degrees(s) % 360, math.degrees(e) % 360


class Tool:
    text_input = False  # True iken Space boşluk karakteridir (blok adı gibi), Enter yerine geçmez
    selecting = False   # True iken fare tıklamaları nesne seçimi yapar (değiştirme araçlarında)

    def __init__(self, ed):
        self.ed = ed
        self.pts = []

    def begin(self):
        """Araç aktif olunca bir kez çağrılır."""

    def last(self):
        return self.pts[-1] if self.pts else None

    def prompt(self):
        return ""

    def on_point(self, p):
        pass

    def on_number(self, v):
        return False

    def on_text(self, text):
        try:
            if self.on_number(float(text)):
                return
        except ValueError:
            pass
        p = self.ed.parse_point(text)
        if p is not None:
            if self.ed.tool is self:
                self.ed.point_input(p)              # ertelenmiş dik vb. editördeki ortak yoldan
            else:
                self.on_point(p)
        else:
            self.ed.message.emit(f"Anlaşılmadı: {text}")

    def on_enter(self):
        self.ed.end_tool()

    def preview(self, cur):
        return []


class LineTool(Tool):
    defers_per = True               # ilk nokta 'dik' ile bir nesneye verilebilir (ertelenmiş dik)

    def prompt(self):
        return "ÇİZGİ  Başlangıç noktası:" if not self.pts else "ÇİZGİ  Sonraki nokta (Enter: bitir):"

    def on_point(self, p):
        if self.pts and p != self.pts[-1]:
            self.ed.create("line", a=self.pts[-1], b=p)
        self.pts = [p]
        self.ed.toolChanged.emit()

    def preview(self, cur):
        return [[self.pts[-1], cur]] if self.pts else []


class PolylineTool(Tool):
    defers_per = True

    def prompt(self):
        return "POLİLİNE  Başlangıç noktası:" if not self.pts else "POLİLİNE  Sonraki nokta (C: kapat, Enter: bitir):"

    def on_point(self, p):
        if not self.pts or p != self.pts[-1]:
            self.pts.append(p)
        self.ed.toolChanged.emit()

    def on_text(self, text):
        if text.strip().upper() == "C" and len(self.pts) >= 3:
            self.finish(close=True)
        else:
            super().on_text(text)

    def on_enter(self):
        self.finish()

    def finish(self, close=False):
        if len(self.pts) >= 2:
            self.ed.create("pline", pts=self.pts, close=close)
        self.ed.end_tool()

    def preview(self, cur):
        return [self.pts + [cur]] if self.pts else []


class RectTool(Tool):
    def prompt(self):
        return "DİKDÖRTGEN  İlk köşe:" if not self.pts else "DİKDÖRTGEN  Karşı köşe (@genişlik,yükseklik yazılabilir):"

    @staticmethod
    def corners(a, b):
        return [a, (b[0], a[1]), b, (a[0], b[1])]

    def on_point(self, p):
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        elif p[0] != self.pts[0][0] and p[1] != self.pts[0][1]:
            self.ed.create("pline", pts=self.corners(self.pts[0], p), close=True)
            self.ed.end_tool()

    def preview(self, cur):
        return [self.corners(self.pts[0], cur) + [self.pts[0]]] if self.pts else []


class CircleTool(Tool):
    def prompt(self):
        return "DAİRE  Merkez:" if not self.pts else "DAİRE  Yarıçap (tıkla ya da sayı yaz):"

    def _make(self, r):
        if r > 0:
            self.ed.create("circle", c=self.pts[0], r=r)
            self.ed.end_tool()

    def on_point(self, p):
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        else:
            self._make(math.dist(self.pts[0], p))

    def on_number(self, v):
        if self.pts:
            self._make(v)
            return True
        return False

    def preview(self, cur):
        return [arc_pts(self.pts[0], math.dist(self.pts[0], cur), 0, 2 * math.pi)] if self.pts else []


class ArcTool(Tool):
    def prompt(self):
        return ["YAY  Başlangıç noktası:", "YAY  İkinci nokta (yay üzerinde):", "YAY  Bitiş noktası:"][len(self.pts)]

    def on_point(self, p):
        self.pts.append(p)
        if len(self.pts) < 3:
            self.ed.toolChanged.emit()
            return
        arc = arc_from3(*self.pts)
        if arc:
            (cx, cy), r, a0, a1 = arc
            self.ed.create("arc", c=(cx, cy), r=r, a0=a0, a1=a1)
        else:
            self.ed.message.emit("Üç nokta doğrusal; yay çizilemedi.")
        self.ed.end_tool()

    def preview(self, cur):
        if len(self.pts) == 1:
            return [[self.pts[0], cur]]
        if len(self.pts) == 2:
            arc = arc_from3(self.pts[0], self.pts[1], cur)
            if arc:
                (cx, cy), r, a0, a1 = arc
                return [arc_pts((cx, cy), r, math.radians(a0), math.radians(a1))]
            return [self.pts + [cur]]
        return []


TOOLS = {"line": LineTool, "pline": PolylineTool, "rect": RectTool, "circle": CircleTool, "arc": ArcTool}
