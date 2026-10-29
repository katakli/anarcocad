"""Katman paneli: görünürlük, renk, çizgi tipi, kalınlık; yeni / sil / geçerli yap."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QColorDialog, QInputDialog, QMenu, QMessageBox, QTreeWidget, QTreeWidgetItem

from ezdxf.colors import DXF_DEFAULT_COLORS, int2rgb, rgb2int

from . import props


def layer_rgb(layer):
    if layer.dxf.hasattr("true_color"):
        return tuple(int2rgb(layer.dxf.true_color))
    idx = abs(layer.color)
    c = DXF_DEFAULT_COLORS[idx if 0 < idx < 256 else 7]
    return tuple(int2rgb(c))


def _swatch(rgb):
    pm = QPixmap(14, 14)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setBrush(QColor(*rgb))
    p.setPen(QColor(120, 120, 120))
    p.drawRect(0, 0, 13, 13)
    p.end()
    return QIcon(pm)


class LayerPanel(QTreeWidget):
    layerToggled = Signal(str, bool)
    layerEdited = Signal()              # renk / çizgi tipi / kalınlık değişti ya da katman eklendi-silindi
    layerCurrent = Signal(str)

    def __init__(self):
        super().__init__()
        self.setHeaderLabels(["Katman", "Renk", "Çizgi tipi", "Kalınlık"])
        self.setRootIsDecorated(False)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.itemChanged.connect(self._changed)
        self.itemDoubleClicked.connect(self._double)
        self._busy = False
        self.doc = None
        self.current = "0"
        self.used = lambda name: False     # katman kullanımda mı (ana pencere atar)

    def load(self, doc, current=None):
        self.doc = doc
        if current:
            self.current = current
        self._busy = True
        self.clear()
        for layer in sorted(doc.layers, key=lambda l: l.dxf.name.lower()):
            name = layer.dxf.name
            item = QTreeWidgetItem([name, props.color_text(props.layer_color(layer)) if layer.dxf.hasattr("true_color") else "",
                                    layer.dxf.get("linetype", "Continuous"), props.lw_text(layer.dxf.get("lineweight", props.LW_DEFAULT))])
            if not layer.dxf.hasattr("true_color"):
                item.setText(1, props.color_text(("aci", abs(layer.color))))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Checked if layer.is_on() else Qt.Unchecked)
            item.setIcon(1, _swatch(layer_rgb(layer)))
            if name == self.current:
                f = QFont(item.font(0)); f.setBold(True)
                item.setFont(0, f)
            self.addTopLevelItem(item)
        for c in range(4):
            self.resizeColumnToContents(c)
        self._busy = False

    def _changed(self, item, col):
        if not self._busy and col == 0:
            self.layerToggled.emit(item.text(0), item.checkState(0) == Qt.Checked)

    def _layer(self, item):
        return self.doc.layers.get(item.text(0))

    # ---- düzenleme ----
    def _double(self, item, col):
        layer = self._layer(item)
        if col == 1:
            c = QColorDialog.getColor(QColor(*layer_rgb(layer)), self, "Katman rengi")
            if c.isValid():
                layer.rgb = (c.red(), c.green(), c.blue())
                self._edited()
        elif col == 2:
            m = QMenu(self)
            for n in sorted((l.dxf.name for l in self.doc.linetypes if l.dxf.name.upper() not in (props.BYLAYER, props.BYBLOCK)), key=str.lower):
                m.addAction(n)
            act = m.exec(self.viewport().mapToGlobal(self.visualItemRect(item).bottomLeft()))
            if act:
                layer.dxf.linetype = act.text()
                self._edited()
        elif col == 3:
            m = QMenu(self)
            for v in (props.LW_DEFAULT, *props.LINEWEIGHTS):
                m.addAction(props.lw_text(v)).setData(v)
            act = m.exec(self.viewport().mapToGlobal(self.visualItemRect(item).bottomLeft()))
            if act:
                layer.dxf.lineweight = act.data()
                self._edited()

    def _edited(self):
        self.load(self.doc)
        self.layerEdited.emit()

    def _menu(self, pos):
        item = self.itemAt(pos)
        m = QMenu(self)
        new = m.addAction("Yeni katman…")
        cur = m.addAction("Geçerli yap") if item else None
        dele = m.addAction("Sil") if item else None
        act = m.exec(self.viewport().mapToGlobal(pos))
        if act is None:
            return
        if act is new:
            name, ok = QInputDialog.getText(self, "Yeni katman", "Katman adı:")
            name = name.strip()
            if not ok or not name:
                return
            if name in self.doc.layers:
                QMessageBox.information(self, "Katman", "Bu adda bir katman zaten var.")
                return
            self.doc.layers.add(name)
            self._edited()
            self.layerCurrent.emit(name)
        elif act is cur:
            self.layerCurrent.emit(item.text(0))
        elif act is dele:
            name = item.text(0)
            if name in ("0", "Defpoints") or name == self.current:
                QMessageBox.information(self, "Katman", f"“{name}” silinemez (varsayılan ya da geçerli katman).")
            elif self.used(name):
                QMessageBox.information(self, "Katman", f"“{name}” katmanında nesneler var; önce onları silin ya da başka katmana taşıyın.")
            else:
                self.doc.layers.remove(name)
                self._edited()
