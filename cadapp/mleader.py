"""Çoklu leader (MLEADER): ok ucu, kırılma noktası, yazı. Stil penceresi (MLEADERSTYLE)."""
from ezdxf.math import Vec2

from . import tools
from .tools import Tool

DEFAULT_STYLE = "Standard"
BASE_CHAR_H = 4.0                       # Standard stilinin yazı yüksekliği; ölçek = istenen yükseklik / bu değer


def style_names(doc):
    return sorted(doc.mleader_styles.object_dict.keys(), key=str.casefold)


def current_style(ed):
    name = getattr(ed, "mleader_style", DEFAULT_STYLE)
    return name if name in ed.cad.doc.mleader_styles.object_dict else DEFAULT_STYLE


def text_height(ed):
    return getattr(ed.text, "height", None) or ed.dim.text_h or BASE_CHAR_H


def make_mleader(ed, target, knee, text, landing=None):
    """MULTILEADER ekler (geri alınabilir); eklenen nesne."""
    style = current_style(ed)
    st = ed.cad.doc.mleader_styles.object_dict[style]
    base = st.dxf.get("char_height", BASE_CHAR_H) or BASE_CHAR_H
    k = text_height(ed) / base

    def build(sp, at):
        b = sp.add_multileader_mtext(style)
        b.set_overall_scaling(k)
        b.quick_leader(text, target=Vec2(*target), segment1=Vec2(*knee), segment2=Vec2(*landing) if landing else None)
        e = b.multileader
        for key in ("layer", "color", "linetype", "lineweight"):
            if key in at:
                e.dxf.set(key, at[key])
        return [e]
    return ed.add_entities(build)


class MLeaderTool(Tool):
    NAME = "ÇOKLU LEADER"

    @property
    def text_input(self):
        return len(self.pts) >= 2

    def prompt(self):
        if not self.pts:
            return "MLEADER  Ok ucu (leader'ın gösterdiği nokta):"
        if len(self.pts) == 1:
            return "MLEADER  Kırılma/yazı yönü noktası:"
        return "MLEADER  Yazıyı yazın (\\P: satır sonu, Enter: bitir):"

    def on_point(self, p):
        if len(self.pts) < 2 and (not self.pts or p != self.pts[-1]):
            self.pts.append(p)
            self.ed.toolChanged.emit()

    def on_text(self, text):
        if len(self.pts) >= 2 and text.strip():
            make_mleader(self.ed, self.pts[0], self.pts[1], text.strip())
            self.ed.end_tool()
        else:
            super().on_text(text)

    def on_enter(self):
        self.ed.end_tool()

    def preview(self, cur):
        return [self.pts + [cur]] if self.pts and len(self.pts) < 2 else ([self.pts] if len(self.pts) == 2 else [])


def style_dialog(parent, ed):
    from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QInputDialog, QPushButton, QHBoxLayout, QWidget)
    doc = ed.cad.doc
    dlg = QDialog(parent)
    dlg.setWindowTitle("Çoklu leader stilleri")
    f = QFormLayout(dlg)
    cb = QComboBox(); cb.addItems(style_names(doc)); cb.setCurrentText(current_style(ed))
    arrow, gap, ch = (QDoubleSpinBox() for _ in range(3))
    for s in (arrow, gap, ch):
        s.setRange(0.0001, 1e6); s.setDecimals(4)
    row = QWidget(); hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0)
    hl.addWidget(cb, 1); b_new = QPushButton("Yeni…"); hl.addWidget(b_new)
    f.addRow("Stil", row); f.addRow("Ok boyutu", arrow); f.addRow("Yazı yüksekliği", ch); f.addRow("Ayak aralığı", gap)

    def load():
        st = doc.mleader_styles.object_dict[cb.currentText()]
        arrow.setValue(st.dxf.get("arrow_head_size", 4.0)); ch.setValue(st.dxf.get("char_height", 4.0)); gap.setValue(st.dxf.get("landing_gap_size", 2.0))
    load(); cb.currentIndexChanged.connect(lambda _i: load())

    def new():
        name, ok = QInputDialog.getText(dlg, "Yeni stil", "Stil adı:")
        name = name.strip()
        if ok and name and name not in doc.mleader_styles.object_dict:
            doc.mleader_styles.duplicate_entry(cb.currentText(), name)
            cb.addItem(name); cb.setCurrentText(name)
    b_new.clicked.connect(new)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); f.addRow(bb)
    if dlg.exec():
        st = doc.mleader_styles.object_dict[cb.currentText()]
        st.dxf.arrow_head_size, st.dxf.char_height, st.dxf.landing_gap_size = arrow.value(), ch.value(), gap.value()
        ed.mleader_style = cb.currentText()
        ed.cad.modified = True
        ed.message.emit(f"Geçerli leader stili: {cb.currentText()}")


tools.TOOLS["mleader"] = MLeaderTool


# ---- hizala / topla ----
from ezdxf.math import Vec3  # noqa: E402

from .modify import ModifyTool  # noqa: E402


def _anchor(ml):
    return ml.context.mtext.insert if ml.context.mtext is not None else ml.context.base_point


def shifted(ml, dx, dy):
    """Yazıyı ve leader ayağını (dx, dy) kadar kaydırılmış kopya; ok uçları yerinde kalır."""
    n = ml.copy()
    c = n.context
    d = Vec3(dx, dy, 0)
    c.base_point = Vec3(c.base_point) + d
    if c.mtext is not None:
        c.mtext.insert = Vec3(c.mtext.insert) + d
    for L in c.leaders:
        L.last_leader_point = Vec3(L.last_leader_point) + d
    return n


def align(mls, ref, direction, spacing=None):
    """mls yazılarını ref'in yazı noktasından geçen, direction yönlü doğruya dizer. spacing verilirse bu aralıkla eşit dağıtır.
    (eski, yeni) listeleri."""
    import math
    a = _anchor(ref)
    L = math.hypot(direction[0], direction[1])
    if L < 1e-12:
        return [], []
    ux, uy = direction[0] / L, direction[1] / L
    items = sorted(mls, key=lambda m: (_anchor(m).x - a.x) * ux + (_anchor(m).y - a.y) * uy)
    olds, news = [], []
    t0 = None
    for i, m in enumerate(items):
        p = _anchor(m)
        t = (p.x - a.x) * ux + (p.y - a.y) * uy
        if spacing is not None:
            if t0 is None:
                t0 = (_anchor(items[0]).x - a.x) * ux + (_anchor(items[0]).y - a.y) * uy
            t = t0 + i * spacing
        q = (a.x + ux * t, a.y + uy * t)
        dx, dy = q[0] - p.x, q[1] - p.y
        if abs(dx) < 1e-12 and abs(dy) < 1e-12:
            continue
        olds.append(m)
        news.append(shifted(m, dx, dy))
    return olds, news


def collect(ed, mls, at_point):
    """Birden çok yazılı leader'ı tek leader'da toplar: yazılar alt alta, her ok ucu korunur. Yeni nesne listesi."""
    from ezdxf.render.mleader import ConnectionSide
    first = mls[0]
    doc = ed.cad.doc
    style = next((n for n, s in doc.mleader_styles.object_dict.items() if s.dxf.handle == first.dxf.get("style_handle")), current_style(ed))
    text = "\\P".join(m.context.mtext.default_content for m in mls if m.context.mtext is not None)
    tips = [Vec2(ln.vertices[0].x, ln.vertices[0].y) for m in mls for L in m.context.leaders for ln in L.lines if ln.vertices]
    scale = first.context.scale or 1.0
    ch = first.context.char_height

    def build(sp, at):
        b = sp.add_multileader_mtext(style)
        b.set_overall_scaling(scale)
        b.set_content(text, char_height=ch / scale if scale else ch)
        for t in tips:
            b.add_leader_line(ConnectionSide.left, [t])
        b.build(insert=Vec2(*at_point))
        e = b.multileader
        for key in ("layer", "color"):
            if first.dxf.hasattr(key):
                e.dxf.set(key, first.dxf.get(key))
        return [e]
    return build


class MLeaderAlignTool(ModifyTool):
    NAME = "LEADER HİZALA"

    def __init__(self, ed):
        super().__init__(ed)
        self.ref, self.spacing = None, None

    def ready(self):
        self.sel = [e for e in self.sel if e.dxftype() == "MULTILEADER"]
        if len(self.sel) < 2:
            self.ed.message.emit("En az iki çoklu leader seçin.")
            self.ed.end_tool()

    def stage_prompt(self):
        if self.ref is None:
            return "MLEADERALIGN  Hizalanacak leader'ı (referans) tıklayın:"
        sp = f" aralık {self.spacing:g}" if self.spacing is not None else ""
        return f"MLEADERALIGN  Doğrultu noktası (sayı yazın: eşit aralık{sp}):"

    def on_text(self, text):
        if self.ref is not None:
            try:
                self.spacing = float(text.strip().replace(",", "."))
                self.ed.toolChanged.emit()
                return
            except ValueError:
                pass
        super().on_text(text)

    def on_point(self, p):
        if self.stage != 1:
            return
        if self.ref is None:
            e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
            if e is None or e.dxftype() != "MULTILEADER":
                self.ed.message.emit("Çoklu leader tıklayın.")
                return
            self.ref = e
            self.ed.toolChanged.emit()
            return
        a = _anchor(self.ref)
        olds, news = align(self.sel, self.ref, (p[0] - a.x, p[1] - a.y), self.spacing)
        if olds:
            self.ed.replace(olds, news, select_new=False)
        self.ed.message.emit(f"{len(olds)} leader hizalandı.")
        self.ed.end_tool()

    def preview(self, cur):
        if self.ref is None:
            return []
        a = _anchor(self.ref)
        return [[(a.x, a.y), cur]]


class MLeaderCollectTool(ModifyTool):
    NAME = "LEADER TOPLA"

    def ready(self):
        self.sel = [e for e in self.sel if e.dxftype() == "MULTILEADER" and e.context.mtext is not None]
        if len(self.sel) < 2:
            self.ed.message.emit("Yazılı en az iki çoklu leader seçin.")
            self.ed.end_tool()

    def stage_prompt(self):
        return "MLEADERCOLLECT  Toplanan yazının yeri:"

    def on_point(self, p):
        if self.stage != 1:
            return
        build = collect(self.ed, self.sel, p)
        ed = self.ed
        olds = list(self.sel)
        made = build(ed.space, {})
        for e in made:
            ed.space.unlink_entity(e)
        ed.replace(olds, made, select_new=False)
        ed.message.emit(f"{len(olds)} leader tek leader'da toplandı.")
        ed.end_tool()


tools.TOOLS.update({"mleaderalign": MLeaderAlignTool, "mleadercollect": MLeaderCollectTool})
