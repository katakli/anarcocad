"""Ek ölçü araçları: koordinat ölçüsü (DIMORDINATE), yay boyu ölçüsü (DIMARC), ölçü aralığı (DIMSPACE), ölçü kesme (DIMBREAK)."""
import math

from ezdxf.entities.dimstyleoverride import DimStyleOverride
from ezdxf.math import Vec3

from . import tools
from .dimension import DimTool, _pick_round
from .modify import ModifyTool

TWO_PI = 2 * math.pi


def _xy(v):
    return (v.x, v.y)


class OrdinateTool(DimTool):
    """Koordinat ölçüsü: önce nokta, sonra uç noktası. Uç noktasının yönüne göre X ya da Y değeri yazılır (X / Y yazarak zorlanır)."""
    force = None

    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        return "KOORDİNAT ÖLÇÜSÜ  Özellik noktası:" if not self.pts else "KOORDİNAT ÖLÇÜSÜ  Uç noktası (X / Y: tür zorla, T: metin):"

    def on_text(self, text):
        if not self.awaiting_text and self.pts and text.strip().upper() in ("X", "Y"):
            self.force = text.strip().upper()
            self.ed.message.emit(f"{self.force} koordinatı ölçülecek.")
            return
        super().on_text(text)

    def on_point(self, p):
        if self.awaiting_text:
            return
        if not self.pts:
            self.pts = [p]
            self.ed.toolChanged.emit()
            return
        f = self.pts[0]
        dx, dy = p[0] - f[0], p[1] - f[1]
        xtype = (self.force == "X") if self.force else abs(dy) >= abs(dx)     # uç noktası aşağı/yukarıdaysa X koordinatı
        off = (0.0, dy) if xtype else (dx, 0.0)
        txt = self.text_override
        self.ed.create_dim(lambda m, a, st, ov: m.add_ordinate_dim(feature_location=f, offset=off, dtype=1 if xtype else 0, origin=(0, 0), text=txt,
                                                                  dimstyle=st, override=dict(ov), dxfattribs=a))
        self.force = None
        self.pts = []
        self.ed.toolChanged.emit()

    def preview(self, cur):
        if not self.pts:
            return []
        f = self.pts[0]
        dx, dy = cur[0] - f[0], cur[1] - f[1]
        end = (f[0], cur[1]) if (self.force == "X" if self.force else abs(dy) >= abs(dx)) else (cur[0], f[1])
        return [[f, end, cur]]

    def on_enter(self):
        self.ed.end_tool()


class ArcDimTool(DimTool):
    """Yay boyu ölçüsü: yayı seç, konum belirt."""

    def __init__(self, ed):
        super().__init__(ed)
        self.target = None

    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        return "YAY BOYU ÖLÇÜSÜ  Yay seçin:" if self.target is None else "YAY BOYU ÖLÇÜSÜ  Ölçü yayı konumu (T: metin):"

    def on_point(self, p):
        if self.awaiting_text:
            return
        ed = self.ed
        if self.target is None:
            tol = 10.0 / max(ed.scale, 1e-12)
            e = _pick_round(ed, p, tol)
            if e is None or e.dxftype() != "ARC":
                ed.message.emit("Bir yay seçin (daire değil).")
                return
            self.target = e
            ed.set_selection([e])
            ed.toolChanged.emit()
            return
        e = self.target
        c, r = _xy(e.dxf.center), e.dxf.radius
        s, en = e.dxf.start_angle, e.dxf.end_angle
        if math.dist(p, c) < max(r * 0.05, 1e-6):
            ed.message.emit("Konum yayın merkezine çok yakın.")
            return
        dist = math.dist(p, c) - r                      # ölçü yayının yarıçapı = merkeze uzaklık
        txt = self.text_override
        ed.create_dim(lambda m, a, st, ov: m.add_arc_dim_cra(center=c, radius=r, start_angle=s, end_angle=en, distance=dist, text=txt,
                                                            dimstyle=st, override=dict(ov), dxfattribs=a))
        ed.clear_selection()
        ed.end_tool()

    def preview(self, cur):
        if self.target is None:
            return []
        c = self.target.dxf.center
        return [[(c.x, c.y), cur]]


# ---- DIMSPACE ----
def _normal(d):
    """Lineer/hizalı ölçünün ölçü çizgisi normali ve ölçü çizgisinin tanım noktalarına uzaklığı; olmazsa None."""
    t = d.dxf.dimtype & 7
    if t not in (0, 1):
        return None
    p2, p3, b = _xy(d.dxf.defpoint2), _xy(d.dxf.defpoint3), _xy(d.dxf.defpoint)
    if t == 1:
        L = math.dist(p2, p3)
        if L < 1e-12:
            return None
        ux, uy = (p3[0] - p2[0]) / L, (p3[1] - p2[1]) / L
    else:
        a = math.radians(d.dxf.get("angle", 0))
        ux, uy = math.cos(a), math.sin(a)
    n = (-uy, ux)
    return n, (b[0] - p3[0]) * n[0] + (b[1] - p3[1]) * n[1]


def space_dims(dims, gap):
    """(eski ölçüler, yeni ölçüler): aynı yöndeki lineer/hizalı ölçüler, ilkine (tanım noktalarına en yakın) göre gap aralıkla dizilir.
    gap = 0: hepsi ilkinin hizasına gelir. Yön grupları ayrı işlenir."""
    groups = {}
    for d in dims:
        r = _normal(d)
        if r is None:
            continue
        (nx, ny), off = r
        if nx < -1e-9 or (abs(nx) <= 1e-9 and ny < 0):
            nx, ny, off = -nx, -ny, -off
        groups.setdefault((round(nx, 4), round(ny, 4)), []).append((off, d, (nx, ny)))
    olds, news = [], []
    for key, items in groups.items():
        items.sort(key=lambda t: t[0])
        if len(items) < 2:
            continue
        base = items[0][0]
        for i, (off, d, n) in enumerate(items):
            target = base + i * gap if gap else base
            shift = target - off
            if abs(shift) < 1e-9:
                continue
            nd = d.copy()
            o = DimStyleOverride(nd)
            # n: gruba göre çevrilmiş olabilir; gerçek normali yeniden hesapla
            (rx, ry), _ = _normal(d)
            sgn = 1 if (rx * n[0] + ry * n[1]) > 0 else -1
            sx, sy = rx * shift * sgn, ry * shift * sgn
            b, tm = _xy(d.dxf.defpoint), _xy(d.dxf.text_midpoint)
            nd.dxf.defpoint = Vec3(b[0] + sx, b[1] + sy, 0)
            if d.dxf.dimtype & 128:
                o.user_location_override(Vec3(tm[0] + sx, tm[1] + sy, 0))
            o.render()
            nd.virtual_block_content = None
            from .dimbreak import reapply
            reapply(nd, d)
            olds.append(d)
            news.append(nd)
    return olds, news


class DimSpaceTool(ModifyTool):
    NAME = "ÖLÇÜ ARALIĞI"
    value = None

    def stage_prompt(self):
        return "ÖLÇÜ ARALIĞI  Aralık değeri (0: hizala; Enter: otomatik = ölçü yazı yüksekliği ×2):"

    def on_text(self, text):
        if self.stage == 1:
            try:
                gap = float(text.strip().replace(",", "."))
            except ValueError:
                self.ed.message.emit(f"Anlaşılmadı: {text}")
                return
            self._run(gap)
            return
        super().on_text(text)

    def on_enter(self):
        if self.stage == 1:
            self._run(self.ed.dim.text_h * 2)
        else:
            super().on_enter()

    def _run(self, gap):
        dims = [e for e in self.sel if e.is_alive and e.dxftype() == "DIMENSION"]
        olds, news = space_dims(dims, gap)
        if not olds:
            self.ed.message.emit("Aralanacak aynı yönde en az iki lineer/hizalı ölçü gerekli.")
        else:
            self.ed.replace(olds, news, select_new=False)
            self.ed.message.emit(f"{len(olds)} ölçü yeniden aralandı.")
        self.ed.end_tool()


tools.TOOLS.update({"dimordinate": OrdinateTool, "dimarc": ArcDimTool, "dimspace": DimSpaceTool})
