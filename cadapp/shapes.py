"""Ek çizim araçları: halka (DONUT), revizyon bulutu (REVCLOUD), maske (WIPEOUT), sınır (BOUNDARY), degrade tarama (GRADIENT)."""
import math

from . import tools
from .drawmore import find_boundary
from .tools import Tool


def _area(pts):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


# ---- halka ----
class DonutTool(Tool):
    NAME = "HALKA"

    def __init__(self, ed):
        super().__init__(ed)
        self.inner, self.outer = getattr(ed, "donut_id", 0.0), getattr(ed, "donut_od", 1.0)
        self.stage = 0                                      # 0: iç çap, 1: dış çap, 2: merkezler

    def prompt(self):
        if self.stage == 0:
            return f"HALKA  İç çap <{self.inner:g}>  (Enter: bu değer):"
        if self.stage == 1:
            return f"HALKA  Dış çap <{self.outer:g}>  (Enter: bu değer):"
        return "HALKA  Merkez noktası (Enter: bitir):"

    def on_text(self, text):
        if self.stage < 2:
            try:
                v = float(text.strip().replace(",", "."))
            except ValueError:
                return super().on_text(text)
            self._set(v)
        else:
            super().on_text(text)

    def _set(self, v):
        if self.stage == 0:
            if v < 0:
                self.ed.message.emit("İç çap negatif olamaz.")
                return
            self.inner = v
        else:
            if v <= 0 or v < self.inner:
                self.ed.message.emit("Dış çap iç çaptan büyük olmalı.")
                return
            self.outer = v
        self.stage += 1
        if self.stage == 2:
            self.ed.donut_id, self.ed.donut_od = self.inner, self.outer
        self.ed.toolChanged.emit()

    def on_enter(self):
        if self.stage < 2:
            self._set(self.inner if self.stage == 0 else self.outer if self.outer > self.inner else self.inner + 1)
        else:
            self.ed.end_tool()

    def on_number(self, v):
        return False

    def on_point(self, p):
        if self.stage < 2:
            return
        r, w = (self.inner + self.outer) / 4.0, (self.outer - self.inner) / 2.0

        def build(sp, at):
            e = sp.add_lwpolyline([(p[0] - r, p[1], w, w, 1), (p[0] + r, p[1], w, w, 1)], format="xyseb", close=True, dxfattribs=at)
            return [e]
        self.ed.add_entities(build)

    def preview(self, cur):
        if self.stage < 2:
            return []
        out = []
        for d in {self.inner, self.outer}:
            if d > 0:
                out.append([(cur[0] + d / 2 * math.cos(2 * math.pi * i / 48), cur[1] + d / 2 * math.sin(2 * math.pi * i / 48)) for i in range(49)])
        return out


# ---- revizyon bulutu ----
def cloud_polyline(pts, arc_len, closed=True):
    """Noktalardan geçen yolu yaklaşık arc_len uzunluklu yaylara böler: [(x, y, bulge)] ve kapalı mı. Kabarıklar dışa bakar."""
    if len(pts) < 2:
        return None
    path = list(pts) + ([pts[0]] if closed else [])
    ccw = _area(list(pts)) > 0
    out = []
    for a, b in zip(path, path[1:]):
        L = math.dist(a, b)
        n = max(1, round(L / arc_len))
        for i in range(n):
            t = i / n
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    if not closed:
        out.append(path[-1])
    bulge = 0.5 if (ccw or not closed) else -0.5
    verts = [(x, y, bulge if (closed or i < len(out) - 1) else 0.0) for i, (x, y) in enumerate(out)]
    return verts


class RevCloudTool(Tool):
    NAME = "REVİZYON BULUTU"

    def __init__(self, ed):
        super().__init__(ed)
        self.arc = getattr(ed, "cloud_arc", None) or max(ed.dim.text_h * 3.0, 1.0)

    def prompt(self):
        if not self.pts:
            return f"REVİZYON BULUTU  İlk nokta  (A: yay uzunluğu {self.arc:g}, N: kapalı nesneden)"
        return "REVİZYON BULUTU  Sonraki nokta (Enter / C: kapat ve bitir)"

    def on_text(self, text):
        t = text.strip().upper()
        if t == "A":
            self.ed.message.emit(f"Yay uzunluğunu sayı olarak yazın (şu an {self.arc:g}).")
            self.awaiting_len = True
            return
        if getattr(self, "awaiting_len", False):
            try:
                v = float(text.replace(",", "."))
                if v <= 0:
                    raise ValueError
            except ValueError:
                self.ed.message.emit("Pozitif bir sayı yazın.")
                return
            self.arc = self.ed.cloud_arc = v
            self.awaiting_len = False
            self.ed.toolChanged.emit()
            return
        if t == "C":
            return self.finish()
        if t == "N":
            self.by_object = True
            self.ed.message.emit("Kapalı nesneyi tıklayın (polilin, daire, dikdörtgen).")
            return
        super().on_text(text)

    def on_point(self, p):
        if getattr(self, "by_object", False):
            ed = self.ed
            e = ed.pick(p, 8.0 / max(ed.scale, 1e-12))
            g = ed.index.geo.get(id(e)) if e is not None else None
            pts = g[1].lines[0] if g and g[1].lines else None
            if not pts or math.dist(pts[0], pts[-1]) > 1e-6 * max(1.0, g[1].bbox[2] - g[1].bbox[0]):
                ed.message.emit("Kapalı bir nesne seçin.")
                return
            self.by_object = False
            self.pts = self._thin(pts[:-1])
            self.finish()
            return
        if not self.pts or math.dist(p, self.pts[-1]) > 1e-9:
            self.pts.append(p)
            self.ed.toolChanged.emit()

    @staticmethod
    def _thin(pts):
        """Çok sık örneklenmiş eğriyi (daire) seyrelt: ardışık noktaları arc/4 altında olanları at."""
        return pts

    def on_enter(self):
        self.finish()

    def finish(self):
        if len(self.pts) >= 3:
            verts = cloud_polyline(self.pts, self.arc, True)

            def build(sp, at):
                return [sp.add_lwpolyline(verts, format="xyb", close=True, dxfattribs=at)]
            self.ed.add_entities(build)
        self.ed.end_tool()

    def preview(self, cur):
        return [self.pts + [cur]] if self.pts else []


# ---- maske ----
class WipeoutTool(Tool):
    NAME = "MASKE (WIPEOUT)"

    def prompt(self):
        return "MASKE  İlk köşe (dikdörtgen için karşı köşeyi tıklayın; çokgen için P yazıp noktaları girin, Enter: bitir):" if not self.pts else \
            "MASKE  Sonraki nokta (Enter: bitir)" if getattr(self, "poly", False) else "MASKE  Karşı köşe:"

    def on_text(self, text):
        if text.strip().upper() == "P":
            self.poly = True
            self.pts = []
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def on_point(self, p):
        if getattr(self, "poly", False):
            if not self.pts or math.dist(p, self.pts[-1]) > 1e-9:
                self.pts.append(p)
                self.ed.toolChanged.emit()
            return
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
        elif p[0] != self.pts[0][0] and p[1] != self.pts[0][1]:
            a = self.pts[0]
            self._make([a, (p[0], a[1]), p, (a[0], p[1])])
            self.ed.end_tool()

    def on_enter(self):
        if getattr(self, "poly", False) and len(self.pts) >= 3:
            self._make(self.pts)
        self.ed.end_tool()

    def _make(self, pts):
        def build(sp, at):
            at = {k: v for k, v in at.items() if k in ("layer", "color", "linetype", "lineweight")}
            return [sp.add_wipeout(list(pts), dxfattribs=at)]
        self.ed.add_entities(build)

    def preview(self, cur):
        if not self.pts:
            return []
        if getattr(self, "poly", False):
            return [self.pts + [cur, self.pts[0]]]
        a = self.pts[0]
        return [[a, (cur[0], a[1]), cur, (a[0], cur[1]), a]]


# ---- sınır ----
class BoundaryTool(Tool):
    NAME = "SINIR (BOUNDARY)"

    def prompt(self):
        return "SINIR  Kapalı alanın içine tıklayın (Enter: bitir):"

    def on_point(self, p):
        ed = self.ed
        rings = find_boundary(ed, p)
        if rings is None:
            ed.message.emit("Kapalı alan bulunamadı. Sınırlar kapalı olmalı.")
            return

        def build(sp, at):
            return [sp.add_lwpolyline([tuple(q) for q in r], close=True, dxfattribs=at) for r in rings]
        made = self.ed.add_entities(build)
        ed.message.emit(f"{len(made)} kapalı polilin oluşturuldu.")


# ---- degrade tarama ----
GRADIENT_NAMES = ("LINEAR", "CYLINDER", "INVCYLINDER", "SPHERICAL", "INVSPHERICAL", "HEMISPHERICAL", "INVHEMISPHERICAL", "CURVED", "INVCURVED")


def gradient_dialog(parent, ed):
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QPushButton)
    cfg = ed.__dict__.setdefault("gradient", {"name": "LINEAR", "c1": (0, 90, 200), "c2": (255, 255, 255), "angle": 0.0, "one": False})
    dlg = QDialog(parent)
    dlg.setWindowTitle("Degrade tarama")
    f = QFormLayout(dlg)
    name = QComboBox(); name.addItems(GRADIENT_NAMES); name.setCurrentText(cfg["name"])
    btns, cols = [], [cfg["c1"], cfg["c2"]]

    def mk(i):
        b = QPushButton()

        def paint():
            b.setStyleSheet(f"background-color: rgb{tuple(cols[i])}; min-width: 80px;")
        paint()

        def pick():
            c = QColorDialog.getColor(QColor(*cols[i]), dlg, "Renk")
            if c.isValid():
                cols[i] = (c.red(), c.green(), c.blue())
                paint()
        b.clicked.connect(pick)
        return b
    b1, b2 = mk(0), mk(1)
    ang = QDoubleSpinBox(); ang.setRange(-360, 360); ang.setValue(cfg["angle"])
    one = QCheckBox("Tek renk (ikinci renk beyaza açılır)"); one.setChecked(cfg["one"])
    f.addRow("Tür", name); f.addRow("Renk 1", b1); f.addRow("Renk 2", b2); f.addRow("Açı", ang); f.addRow(one)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); f.addRow(bb)
    if dlg.exec():
        cfg.update(name=name.currentText(), c1=tuple(cols[0]), c2=tuple(cols[1]), angle=ang.value(), one=one.isChecked())
        return True
    return False


def make_gradient(sp, at, rings, cfg):
    h = sp.add_hatch(color=at.get("color", 256), dxfattribs={k: v for k, v in at.items() if k != "color"})
    h.set_gradient(color1=cfg["c1"], color2=cfg["c2"], rotation=cfg["angle"], name=cfg["name"], one_color=1 if cfg["one"] else 0)
    for i, ring in enumerate(rings):
        h.paths.add_polyline_path([tuple(q) for q in ring], is_closed=True, flags=1 if i == 0 else 16)
    return h


class GradientTool(Tool):
    NAME = "DEGRADE TARAMA"

    def begin(self):
        self.ed.dialogRequested.emit("gradient_dialog")

    def prompt(self):
        return "DEGRADE  Taranacak alanın içine tıklayın (Enter: bitir):"

    def on_point(self, p):
        rings = find_boundary(self.ed, p)
        if rings is None:
            self.ed.message.emit("Kapalı alan bulunamadı. Sınırlar kapalı olmalı.")
            return
        cfg = self.ed.__dict__.setdefault("gradient", {"name": "LINEAR", "c1": (0, 90, 200), "c2": (255, 255, 255), "angle": 0.0, "one": False})
        self.ed.add_entities(lambda sp, at: [make_gradient(sp, at, rings, cfg)])


tools.TOOLS.update({"donut": DonutTool, "revcloud": RevCloudTool, "wipeout": WipeoutTool, "boundary": BoundaryTool, "gradient": GradientTool})
