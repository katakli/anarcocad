"""Özellikler çubuğu: Renk / Çizgi tipi / Kalınlık açılırları (seçime uygulanır, seçim yoksa yeni nesneler için geçerli olur)."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QColorDialog, QComboBox, QDoubleSpinBox, QWidget, QHBoxLayout

from . import props

MORE = "Diğer…"


def swatch(rgb):
    pm = QPixmap(14, 14)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setBrush(QColor(*rgb))
    p.setPen(QColor(120, 120, 120))
    p.drawRect(0, 0, 13, 13)
    p.end()
    return QIcon(pm)


class PropBar(QWidget):
    moreLinetypes = Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self._busy = False
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.color, self.ltype, self.weight = QComboBox(), QComboBox(), QComboBox()
        for c, w in ((self.color, 130), (self.ltype, 150), (self.weight, 130)):
            c.setMinimumWidth(w)
            lay.addWidget(c)
        self.lts = QDoubleSpinBox(); self.lts.setDecimals(3); self.lts.setRange(0.001, 10000); self.lts.setValue(1.0)
        self.lts.setPrefix("Ölçek "); self.lts.setMinimumWidth(110)
        self.lts.setToolTip("Çizgi tipi ölçeği (nesne): seçili nesnelere uygulanır; seçim yoksa yeni nesneler için geçerlidir (CELTSCALE). Etkili ölçek = LTSCALE × bu değer.")
        lay.addWidget(self.lts)
        self.lts.editingFinished.connect(self._lts_picked)
        self.color.activated.connect(self._color_picked)
        self.ltype.activated.connect(self._ltype_picked)
        self.weight.activated.connect(self._weight_picked)
        self.refill()

    # ---- içerik ----
    def refill(self):
        ed = self.win.editor
        self._busy = True
        self.color.clear()
        self.color.addItem(swatch((160, 160, 160)), "KATMANDAN", props.BYLAYER_COLOR)
        self.color.addItem(swatch((110, 110, 110)), "BLOKTAN", props.BYBLOCK_COLOR)
        for n, name in props.BASIC_COLORS:
            self.color.addItem(swatch(props.aci_rgb(n)), name, ("aci", n))
        self.color.addItem(MORE, None)
        self.ltype.clear()
        self.ltype.addItem("KATMANDAN", props.BYLAYER)
        self.ltype.addItem("BLOKTAN", props.BYBLOCK)
        if ed:
            for lt in sorted((l.dxf.name for l in ed.cad.doc.linetypes if l.dxf.name.upper() not in (props.BYLAYER, props.BYBLOCK)), key=str.lower):
                self.ltype.addItem(lt, lt)
        self.ltype.addItem(MORE, None)
        self.weight.clear()
        for v in (props.LW_BYLAYER, props.LW_BYBLOCK, props.LW_DEFAULT, *props.LINEWEIGHTS):
            self.weight.addItem(props.lw_text(v), v)
        self._busy = False
        self.sync()

    def _select(self, combo, value, label=None):
        i = combo.findData(value)
        if i < 0 and label is not None:
            combo.insertItem(combo.count() - 1 if combo is not self.weight else combo.count(), label, value)
            i = combo.findData(value)
        combo.setCurrentIndex(max(i, 0))

    def sync(self):
        """Seçili nesnelerin ortak özelliğini (yoksa geçerli ayarı) gösterir."""
        ed = self.win.editor
        if ed is None:
            return
        self._busy = True
        sel = [e for e in ed.selection if e.is_alive]
        if sel:
            cols = {props.entity_color(e) for e in sel}
            lts = {props.entity_linetype(e) for e in sel}
            lws = {props.entity_lineweight(e) for e in sel}
            col = cols.pop() if len(cols) == 1 else None
            lt = lts.pop() if len(lts) == 1 else None
            lw = lws.pop() if len(lws) == 1 else None
        else:
            col, lt, lw = ed.cur_color, ed.cur_linetype, ed.cur_lineweight
        self.lts.setValue(sel[0].dxf.get("ltscale", 1.0) if sel else ed.cur_ltscale)
        if col is None:
            self.color.setCurrentIndex(-1)
        else:
            self._select(self.color, col, props.color_text(col) if col[0] == "rgb" or col[1] not in (0, 256, 1, 2, 3, 4, 5, 6, 7) else None)
        if lt is None:
            self.ltype.setCurrentIndex(-1)
        else:
            self._select(self.ltype, lt if lt.upper() not in (props.BYLAYER, props.BYBLOCK) else lt.upper(), lt)
        if lw is None:
            self.weight.setCurrentIndex(-1)
        else:
            self._select(self.weight, lw, props.lw_text(lw))
        self._busy = False

    # ---- kullanıcı seçimi ----
    def _targets(self):
        ed = self.win.editor
        return [e for e in ed.selection if e.is_alive] if ed else []

    def _color_picked(self, _i):
        if self._busy:
            return
        ed = self.win.editor
        spec = self.color.currentData()
        if spec is None:                                  # Diğer…
            c = QColorDialog.getColor(parent=self.win, title="Renk")
            if not c.isValid():
                self.sync()
                return
            spec = ("rgb", (c.red() << 16) | (c.green() << 8) | c.blue())
        sel = self._targets()
        if sel:
            ed.set_props(sel, color=spec)
        else:
            ed.cur_color = spec
        self.sync()

    def _ltype_picked(self, _i):
        if self._busy:
            return
        ed = self.win.editor
        lt = self.ltype.currentData()
        if lt is None:
            self.moreLinetypes.emit()
            self.refill()
            return
        sel = self._targets()
        if sel:
            ed.set_props(sel, linetype=lt)
        else:
            ed.cur_linetype = lt
        self.sync()

    def _lts_picked(self):
        if self._busy:
            return
        ed = self.win.editor
        v = self.lts.value()
        sel = [e for e in self._targets() if abs(e.dxf.get("ltscale", 1.0) - v) > 1e-9]
        if self._targets():
            if sel:
                ed.set_props(sel, ltscale=v)
        else:
            ed.cur_ltscale = v
        self.sync()

    def _weight_picked(self, _i):
        if self._busy:
            return
        ed = self.win.editor
        v = self.weight.currentData()
        sel = self._targets()
        if sel:
            ed.set_props(sel, lineweight=v)
        else:
            ed.cur_lineweight = v
        self.sync()
