"""Ek çizim araçları: çokgen, elips, nokta, tarama (hatch)."""
import math

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QVBoxLayout)

from . import tools
from .tools import Tool, arc_pts


# ---- çokgen ----
class PolygonTool(Tool):
    NAME = "ÇOKGEN"

    def prompt(self):
        ed = self.ed
        mode = "çembere içten (I)" if ed.poly_inscribed else "çembere dıştan (C)"
        if not self.pts:
            return f"ÇOKGEN  Kenar sayısı={ed.poly_n}  Merkez noktası (sayı yaz: kenar sayısı):"
        return f"ÇOKGEN  {mode}  Yarıçap (tıkla ya da sayı yaz; I/C yaz: tür):"

    def on_number(self, v):
        if not self.pts:
            if v >= 3 and float(v).is_integer():
                self.ed.poly_n = int(v)
                self.ed.toolChanged.emit()
                return True
            return False
        self._make_r(v)
        return True

    def on_text(self, text):
        t = text.strip().upper()
        if self.pts and t in ("I", "C"):
            self.ed.poly_inscribed = t == "I"
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def vertices(self, c, p=None, r=None):
        n, ed = self.ed.poly_n, self.ed
        ang0 = math.atan2(p[1] - c[1], p[0] - c[0]) if p else math.pi / 2
        if r is None:
            r = math.dist(c, p)
        if not ed.poly_inscribed:                    # r = kenar ortası uzaklığı → köşe yarıçapı
            r = r / math.cos(math.pi / n)
            ang0 -= math.pi / n if p else 0
        return [(c[0] + r * math.cos(ang0 + 2 * math.pi * k / n), c[1] + r * math.sin(ang0 + 2 * math.pi * k / n)) for k in range(n)]

    def _make_r(self, r):
        if r > 0:
            self.ed.create("pline", pts=self.vertices(self.pts[0], r=r), close=True)
            self.ed.end_tool()

    def on_point(self, p):
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        elif math.dist(self.pts[0], p) > 1e-9:
            self.ed.create("pline", pts=self.vertices(self.pts[0], p), close=True)
            self.ed.end_tool()

    def preview(self, cur):
        if not self.pts or math.dist(self.pts[0], cur) < 1e-9:
            return []
        v = self.vertices(self.pts[0], cur)
        return [v + [v[0]]]


# ---- elips ----
def ellipse_axes(a, b, d):
    """Eksen uçları a, b ve diğer yarı eksen d → (merkez, büyük yarı eksen vektörü, oran ≤ 1)."""
    c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    mx, my = (b[0] - a[0]) / 2, (b[1] - a[1]) / 2
    L = math.hypot(mx, my)
    if d > L:                                         # girilen eksen daha uzunsa büyük eksen o olur
        return c, (-my / L * d, mx / L * d), L / d
    return c, (mx, my), d / L


class EllipseTool(Tool):
    NAME = "ELİPS"

    def prompt(self):
        return ["ELİPS  Eksenin ilk ucu:", "ELİPS  Eksenin ikinci ucu:", "ELİPS  Diğer yarı eksen uzunluğu (tıkla ya da sayı yaz):"][len(self.pts)]

    def _make(self, d):
        if d > 1e-9:
            c, major, ratio = ellipse_axes(self.pts[0], self.pts[1], d)
            self.ed.create("ellipse", c=c, major=major, ratio=ratio)
            self.ed.end_tool()

    def _dist(self, p):
        a, b = self.pts
        L = math.dist(a, b)
        return abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / L if L > 1e-12 else 0.0 if False else math.dist(a, p)

    def on_point(self, p):
        if len(self.pts) < 2:
            if self.pts and math.dist(self.pts[0], p) < 1e-9:
                return
            self.pts.append(p)
            self.ed.toolChanged.emit()
        else:
            c = ((self.pts[0][0] + self.pts[1][0]) / 2, (self.pts[0][1] + self.pts[1][1]) / 2)
            self._make(math.dist(c, p) if False else self._dist(p))

    def on_number(self, v):
        if len(self.pts) == 2:
            self._make(v)
            return True
        return False

    def preview(self, cur):
        if len(self.pts) == 1:
            return [[self.pts[0], cur]]
        if len(self.pts) == 2:
            d = self._dist(cur)
            if d < 1e-9:
                return [[self.pts[0], self.pts[1]]]
            c, (mx, my), ratio = ellipse_axes(self.pts[0], self.pts[1], d)
            return [[(c[0] + mx * math.cos(t) - my * ratio * math.sin(t), c[1] + my * math.cos(t) + mx * ratio * math.sin(t))
                     for t in (2 * math.pi * k / 72 for k in range(73))]]
        return []


# ---- nokta ----
class PointTool(Tool):
    NAME = "NOKTA"

    def prompt(self):
        return "NOKTA  Nokta (Enter: bitir):"

    def on_point(self, p):
        self.ed.create("point", p=p)


# ---- tarama ----
def find_boundary(ed, p):
    """p noktasını çevreleyen en küçük kapalı bölge: [dış halka, ada/delik halkaları…] (nokta listeleri) ya da None."""
    from shapely.geometry import LineString, Point
    from shapely.ops import polygonize, unary_union
    ed.ensure_index()
    base = 60.0 / max(ed.scale, 1e-12)
    pt = Point(p)
    whole = None
    for k in range(14):
        r = base * 2 ** k
        win = (p[0] - r, p[1] - r, p[0] + r, p[1] + r)
        lines = []
        for e, g in ed.index.query(win):
            if g.boxlike or not ed._selectable(e):
                continue
            lines += [LineString(pts) for pts in g.lines if len(pts) >= 2]
        if not lines:
            continue
        polys = list(polygonize(unary_union(lines)))
        inside = [pg for pg in polys if pg.contains(pt)]
        if inside:
            best = min(inside, key=lambda g: g.area)
            b = best.bounds
            if b[0] > win[0] and b[1] > win[1] and b[2] < win[2] and b[3] < win[3]:
                whole = best, polys
                break
    if whole is None:
        return None
    best, polys = whole
    rings = [list(best.exterior.coords)[:-1]] + [list(i.coords)[:-1] for i in best.interiors]
    islands = [pg for pg in polys if pg is not best and best.contains(pg.representative_point()) and pg.area < best.area]
    outer = [pg for pg in islands if not any(o is not pg and o.contains(pg.representative_point()) and o.area > pg.area for o in islands)]
    rings += [list(pg.exterior.coords)[:-1] for pg in outer]
    return rings


def hatch_patterns():
    from ezdxf.tools import pattern as P
    names = sorted(P.load().keys())
    pri = ["SOLID", "ANSI31", "ANSI32", "ANSI33", "ANSI37", "ANSI38", "EARTH", "BRICK", "CROSS", "DOTS", "GRAVEL", "HONEY", "LINE", "NET", "STEEL", "ZIGZAG", "AR-CONC", "AR-SAND", "AR-HBONE"]
    rest = [n for n in names if n not in pri]
    return [n for n in pri if n == "SOLID" or n in names] + rest


_pattern_icons = {}
ICON = 64


def pattern_icon(name, size=ICON):
    """Tarama deseninin küçük görseli: kare içinde, desen aralığına göre otomatik ölçekli (birkaç tekrar görünsün)."""
    key = (name, size)
    if key in _pattern_icons:
        return _pattern_icons[key]
    from PySide6.QtCore import QLineF, Qt
    from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen
    im = QImage(size, size, QImage.Format_RGB32)
    im.fill(QColor("white"))
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#888"), 1))
    p.drawRect(0, 0, size - 1, size - 1)
    side = 10.0
    k = (size - 4) / side
    if name == "SOLID":
        p.fillRect(2, 2, size - 4, size - 4, QColor("#333"))
    else:
        try:
            import ezdxf
            from ezdxf.render import hatching
            from ezdxf.tools import pattern as P
            lines = P.load().get(name) or []
            spans = [math.hypot(*l[2][:2]) for l in lines if len(l) > 2 and math.hypot(*l[2][:2]) > 1e-9]
            spans += [sum(abs(d) for d in l[3]) for l in lines if len(l) > 3 and l[3]]
            ref = max(spans) if spans else 1.0
            scale = (side / 3.0) / ref                # en büyük tekrar ≈ karenin üçte biri
            segs = None
            for _ in range(6):                        # çok sıksa (yarım kalmasın) ölçeği büyütüp yeniden dene
                doc = ezdxf.new()
                h = doc.modelspace().add_hatch()
                h.set_pattern_fill(name, scale=scale)
                h.paths.add_polyline_path([(0, 0), (side, 0), (side, side), (0, side)], is_closed=True)
                segs = []
                for a, b in hatching.hatch_entity(h, jiggle_origin=False):
                    segs.append((a, b))
                    if len(segs) > 3000:
                        segs = None
                        break
                if segs is not None:
                    break
                scale *= 2
            p.setPen(QPen(QColor("#222"), 1))
            for a, b in segs or ():
                x1, y1, x2, y2 = 2 + a.x * k, size - 2 - a.y * k, 2 + b.x * k, size - 2 - b.y * k
                if abs(x1 - x2) < 0.3 and abs(y1 - y2) < 0.3:
                    p.drawPoint(round(x1), round(y1))
                else:
                    p.drawLine(QLineF(x1, y1, x2, y2))
        except Exception:
            p.drawText(im.rect(), Qt.AlignCenter, "?")
    p.end()
    _pattern_icons[key] = QIcon(QPixmap_from(im))
    return _pattern_icons[key]


def QPixmap_from(im):
    from PySide6.QtGui import QPixmap
    return QPixmap.fromImage(im)


class HatchDialog(QDialog):
    """Desen seçimi küçük görsellerle (ızgara); ada göre arama, ölçek ve açı."""

    def __init__(self, parent, ed):
        super().__init__(parent)
        from PySide6.QtCore import QSize, Qt
        from PySide6.QtWidgets import QLineEdit, QListView, QListWidget, QListWidgetItem
        self.ed = ed
        self.setWindowTitle("Tarama")
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Desen ara (ör. ANSI, AR-, BRICK)")
        self.search.setClearButtonEnabled(True)
        lay.addWidget(self.search)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setIconSize(QSize(ICON, ICON))
        self.grid.setGridSize(QSize(ICON + 30, ICON + 26))
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setWordWrap(True)
        for n in hatch_patterns():
            it = QListWidgetItem(pattern_icon(n), n)
            it.setData(Qt.UserRole, n)
            it.setToolTip(n)
            self.grid.addItem(it)
        lay.addWidget(self.grid, 1)
        form = QFormLayout()
        self.chosen = QLabel()
        self.scale = QDoubleSpinBox(); self.scale.setDecimals(4); self.scale.setRange(1e-4, 1e6); self.scale.setValue(ed.hatch["scale"])
        self.angle = QDoubleSpinBox(); self.angle.setRange(-360, 360); self.angle.setValue(ed.hatch["angle"])
        form.addRow("Seçili desen", self.chosen)
        form.addRow("Ölçek", self.scale)
        form.addRow("Açı (derece)", self.angle)
        lay.addLayout(form)
        lay.addWidget(QLabel("Desen aralığı ≈ 3 birim × ölçek. Çizim mm ise 20–100 gibi ölçekler gerekebilir.\n"
                             "Görseller deseni tanımak içindir, gerçek ölçeği göstermez. Çift tık: seç ve başla.\n"
                             "Sonra taranacak alanın içine tıklayın (N yazın: nesne seçerek tara)."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.search.textChanged.connect(self._filter)
        self.grid.currentItemChanged.connect(lambda cur, _prev: self.chosen.setText(cur.data(Qt.UserRole) if cur else ""))
        self.grid.itemDoubleClicked.connect(lambda _it: self.accept())
        self.select(ed.hatch["name"])

    def select(self, name):
        from PySide6.QtCore import Qt
        for i in range(self.grid.count()):
            it = self.grid.item(i)
            if it.data(Qt.UserRole) == name:
                self.grid.setCurrentItem(it)
                self.grid.scrollToItem(it)
                return

    def current(self):
        from PySide6.QtCore import Qt
        it = self.grid.currentItem()
        return it.data(Qt.UserRole) if it else self.ed.hatch["name"]

    def _filter(self, text):
        t = text.strip().upper()
        for i in range(self.grid.count()):
            it = self.grid.item(i)
            it.setHidden(bool(t) and t not in it.text().upper())

    def accept(self):
        self.ed.hatch.update(name=self.current(), scale=self.scale.value(), angle=self.angle.value())
        super().accept()


class HatchTool(Tool):
    NAME = "TARAMA"

    def __init__(self, ed):
        super().__init__(ed)
        self.by_object = False

    def begin(self):
        self.ed.dialogRequested.emit("hatch_dialog")

    def prompt(self):
        h = self.ed.hatch
        mode = "Nesneyi seçin (N: alanın içine tıkla modu)" if self.by_object else "Taranacak alanın içine tıklayın (N: nesne seç modu)"
        return f"TARAMA  {h['name']} ölçek {h['scale']:g}  {mode}  (Enter: bitir)"

    def on_text(self, text):
        if text.strip().upper() == "N":
            self.by_object = not self.by_object
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def on_point(self, p):
        ed = self.ed
        if self.by_object:
            e = ed.pick(p, 8.0 / max(ed.scale, 1e-12))
            g = ed.index.geo.get(id(e)) if e is not None else None
            ring = None
            if g and g[1].lines:
                pts = g[1].lines[0]
                if len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-6 * max(1.0, g[1].bbox[2] - g[1].bbox[0]):
                    ring = pts[:-1]
            if ring is None:
                ed.message.emit("Kapalı bir nesne seçin (daire, kapalı polilin, dikdörtgen).")
                return
            rings = [ring]
        else:
            rings = find_boundary(ed, p)
            if rings is None:
                ed.message.emit("Kapalı alan bulunamadı. Sınırlar kapalı olmalı.")
                return
        h = ed.hatch
        ed.create("hatch", rings=rings, name=h["name"], scale=h["scale"], angle=h["angle"])


tools.TOOLS.update({"polygon": PolygonTool, "ellipse": EllipseTool, "point": PointTool, "hatch": HatchTool})
