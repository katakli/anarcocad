"""Yazı: ayarlar ve araçlar (tek satır, çok satırlı, düzenleme)."""
import math

from ezdxf.enums import TextEntityAlignment

from . import tools
from .tools import Tool

JUSTIFY = {"left": TextEntityAlignment.LEFT, "center": TextEntityAlignment.CENTER, "right": TextEntityAlignment.RIGHT}
JUSTIFY_NAMES = {"left": "Sol", "center": "Orta", "right": "Sağ"}
_WORDS = {"SOL": "left", "S": "left", "ORTA": "center", "O": "center", "SAG": "right", "SA": "right", "R": "right", "L": "left", "C": "center"}
_TR = str.maketrans("İıĞğŞşÖöÜüÇç", "IiGgSsOoUuCc")
LINE_SPACING = 1.6            # sonraki satır: yazı yüksekliğinin kaç katı aşağıda


class TextSettings:
    def __init__(self, ed):
        self.style = "Standard"
        self.height = ed.dim.default_text_h()
        self.justify = "left"


def ensure_style(doc, name):
    if name not in doc.styles:
        doc.styles.new(name, dxfattribs={"font": "arial.ttf"})
    return name


def style_height(doc, name):
    """Stil sabit yükseklik tanımlıyorsa o (yoksa 0)."""
    try:
        return float(doc.styles.get(name).dxf.height)
    except Exception:
        return 0.0


class TextTool(Tool):
    NAME = "YAZI"
    text_input = False

    def __init__(self, ed):
        super().__init__(ed)
        self.stage = 0              # 0 nokta, 1 yükseklik, 2 açı, 3 metin
        self.h = ed.text.height
        self.rot = 0.0

    @property
    def text_input(self):
        return self.stage == 3

    def begin(self):
        ensure_style(self.ed.cad.doc, self.ed.text.style)

    def last(self):
        return self.pts[0] if self.pts else None

    def prompt(self):
        t = self.ed.text
        if self.stage == 0:
            return f"YAZI  Başlangıç noktası (Sol/Orta/Sağ: hizalama = {JUSTIFY_NAMES[t.justify]}, stil: {t.style}):"
        if self.stage == 1:
            return f"YAZI  Yazı yüksekliği <{self.h:g}> (sayı yaz ya da tıkla, Enter: bu değer):"
        if self.stage == 2:
            return "YAZI  Yazı açısı <0> (derece yaz ya da tıkla, Enter: 0):"
        return "YAZI  Yazıyı yazın (Enter: bitir):"

    # ---- girişler ----
    def on_point(self, p):
        if self.stage == 0 or self.stage == 3:
            self.pts = [p]
            if self.stage == 0:
                self.stage = 1 if not style_height(self.ed.cad.doc, self.ed.text.style) else 2
                if self.stage == 2:
                    self.h = style_height(self.ed.cad.doc, self.ed.text.style)
            self.ed.toolChanged.emit()
        elif self.stage == 1:
            d = math.dist(self.pts[0], p)
            if d > 1e-9:
                self._set_height(d)
        elif self.stage == 2:
            a = self.pts[0]
            self._set_rot(math.degrees(math.atan2(p[1] - a[1], p[0] - a[0])))

    def on_number(self, v):
        if self.stage == 1 and v > 0:
            self._set_height(v)
            return True
        if self.stage == 2:
            self._set_rot(v)
            return True
        return False

    def on_enter(self):
        if self.stage == 1:
            self._set_height(self.h)
        elif self.stage == 2:
            self._set_rot(0.0)
        elif self.stage == 3:
            self.ed.end_tool()
        else:
            self.ed.end_tool()

    def on_text(self, text):
        if self.stage == 3:
            self._create(text)
        elif self.stage == 0 and text.translate(_TR).upper() in _WORDS:
            self.ed.text.justify = _WORDS[text.translate(_TR).upper()]
            self.ed.message.emit(f"Hizalama: {JUSTIFY_NAMES[self.ed.text.justify]}")
            self.ed.toolChanged.emit()
        else:
            super().on_text(text)

    def _set_height(self, h):
        self.h = self.ed.text.height = h
        self.stage = 2
        self.ed.toolChanged.emit()

    def _set_rot(self, deg):
        self.rot = deg
        self.stage = 3
        self.ed.toolChanged.emit()

    def _create(self, text):
        t = self.ed.text
        p = self.pts[0]
        self.ed.create("text", text=text, p=p, h=self.h, rot=self.rot, style=t.style, align=JUSTIFY[t.justify])
        a = math.radians(self.rot)
        step = LINE_SPACING * self.h
        self.pts = [(p[0] + math.sin(a) * step, p[1] - math.cos(a) * step)]      # sonraki satır
        self.ed.toolChanged.emit()

    def preview(self, cur):
        if not self.pts:
            return []
        p = self.pts[0]
        if self.stage in (1, 2):
            return [[p, cur]]
        a = math.radians(self.rot)
        ux, uy = math.cos(a), math.sin(a)
        w, h = 6 * self.h, self.h
        q = lambda s, t: (p[0] + ux * s - uy * t, p[1] + uy * s + ux * t)
        return [[q(0, 0), q(w, 0), q(w, h), q(0, h), q(0, 0)]]


class MTextTool(Tool):
    """İki köşe (kutu) tıklanır; sonra yazı penceresi açılır."""
    NAME = "ÇOK SATIRLI YAZI"

    def prompt(self):
        return "ÇOK SATIRLI YAZI  " + ("Karşı köşe:" if self.pts else "Kutunun birinci köşesi:")

    def on_point(self, p):
        if not self.pts:
            self.pts.append(p)
            self.ed.toolChanged.emit()
            return
        a = self.pts[0]
        if abs(p[0] - a[0]) < 1e-9:
            self.ed.message.emit("Kutu sıfır genişlikte olamaz.")
            return
        box = (min(a[0], p[0]), max(a[1], p[1]), abs(p[0] - a[0]))      # sol-üst köşe + genişlik
        self.ed.end_tool()
        self.ed.pending = box
        self.ed.dialogRequested.emit("mtext")

    def preview(self, cur):
        if not self.pts:
            return []
        a = self.pts[0]
        return [[a, (cur[0], a[1]), cur, (a[0], cur[1]), a]]


def editable_text(e):
    """Çift tıklayınca düzenleme penceresi açılan nesne: TEXT, MTEXT, ATTDEF, nitelikli INSERT."""
    t = e.dxftype()
    return t in ("TEXT", "MTEXT", "ATTDEF") or (t == "INSERT" and bool(e.attribs))


class TextEditTool(Tool):
    NAME = "YAZI DÜZENLE"

    def begin(self):
        sel = [e for e in self.ed.selection if e.is_alive and editable_text(e)]
        if len(sel) == 1:                                  # seçili tek yazı: doğrudan düzenle
            self.ed.end_tool()
            self.ed.edit_text(sel[0])

    def prompt(self):
        return "YAZI DÜZENLE  Yazıya, nitelik tanımına ya da nitelikli bloğa tıklayın (Esc: vazgeç):"

    def on_point(self, p):
        ed = self.ed
        tol = 10.0 / max(ed.scale, 1e-12)
        ed.ensure_index()
        best = None
        for e, g in ed.index.query((p[0] - tol, p[1] - tol, p[0] + tol, p[1] + tol)):
            if editable_text(e) and ed._selectable(e) and g.distance(p) <= tol:
                best = e
                break
        if best is None:
            ed.message.emit("Düzenlenecek yazı ya da nitelikli blok bulunamadı.")
            return
        ed.end_tool()
        ed.edit_text(best)


tools.TOOLS.update({"text": TextTool, "mtext": MTextTool, "textedit": TextEditTool})
