"""Ölçü ayarları penceresi: sekmeler (Genel / Çizgiler ve uçlar / Yazı) ve canlı önizleme."""
import copy

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from .dimension import ARROWS, DIM_TYPES, STYLE, TICKS, UNIT_FACTOR, ensure_style, override_of, restyle

MY = "Ayarlarım (aşağıdaki değerler)"
COLORS = [(256, "Katmandan"), (0, "Bloktan"), (1, "Kırmızı"), (2, "Sarı"), (3, "Yeşil"), (4, "Camgöbeği"),
          (5, "Mavi"), (6, "Macenta"), (7, "Beyaz/Siyah"), (8, "Koyu gri"), (9, "Açık gri")]
LENGTHS = ("text_h", "arrow_size", "text_gap", "ext_offset", "ext_beyond", "dim_extend", "fixed_ext_len", "base_gap")
PREVIEW_BG = "#1b1d23"

_arrow_icons = {}


def _render(doc, scene):
    from ezdxf.addons.drawing import RenderContext
    from ezdxf.addons.drawing.config import Configuration
    from .view import CadBackend, CadFrontend
    CadFrontend(RenderContext(doc), CadBackend(scene), Configuration(custom_bg_color=PREVIEW_BG)).draw_layout(doc.modelspace())


def arrow_icon(name):
    """Uç tipinin küçük görseli: kısa bir ölçü çizgisinin iki ucu."""
    if name in _arrow_icons:
        return _arrow_icons[name]
    import ezdxf
    doc = ezdxf.new(setup=True)
    msp = doc.modelspace()
    L, a = 8.0, 2.6
    msp.add_line((0, 0), (L, 0))
    if name != "NONE":
        msp.add_arrow(name, (0, 0), a, rotation=180)
        msp.add_arrow(name, (L, 0), a, rotation=0)
    for x in (0, L):
        msp.add_line((x, -1.3), (x, 1.3))
    sc = QGraphicsScene()
    _render(doc, sc)
    for it in sc.items():                   # küçük görselde okunsun: kalın kalem
        if hasattr(it, "pen"):
            pen = it.pen(); pen.setWidthF(1.6); pen.setCosmetic(True); it.setPen(pen)
    from PySide6.QtGui import QImage
    im = QImage(64, 24, QImage.Format_RGB32)
    im.fill(QColor(PREVIEW_BG))
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    from ezdxf import bbox
    from PySide6.QtCore import QRectF
    bb = bbox.extents(msp)                  # kalem kalınlığı kutuyu şişirmesin: geometrinin kendi sınırı
    r = QRectF(bb.extmin.x, bb.extmin.y, bb.size.x, bb.size.y).adjusted(-0.3, -0.3, 0.3, 0.3)
    sc.render(p, im.rect().adjusted(3, 3, -3, -3), r, Qt.KeepAspectRatio)
    p.end()
    _arrow_icons[name] = QIcon(QPixmap.fromImage(im.mirrored(False, True)))      # DXF'te y yukarı
    return _arrow_icons[name]


def preview_doc(s):
    """Önizleme çizimi: dikdörtgen (yatay + dikey ölçü), eğik kenar (hizalı ölçü) ve daire (yarıçap ölçüsü)."""
    import ezdxf
    doc = ezdxf.new(setup=True)
    ensure_style(doc)
    msp = doc.modelspace()
    h = s.text_h or 1.0
    W, H = 16 * h, 8 * h
    msp.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True)
    msp.add_line((W, H), (W + 6 * h, H + 4 * h))
    cx, cy, r = W + 12 * h, H / 2, 3.5 * h
    msp.add_circle((cx, cy), r)
    ov = override_of(s, doc)
    msp.add_linear_dim(base=(0, H + 4 * h), p1=(0, H), p2=(W, H), dimstyle=STYLE, override=dict(ov)).render()
    msp.add_linear_dim(base=(-4 * h, 0), p1=(0, 0), p2=(0, H), angle=90, dimstyle=STYLE, override=dict(ov)).render()
    msp.add_aligned_dim(p1=(W, H), p2=(W + 6 * h, H + 4 * h), distance=2.5 * h, dimstyle=STYLE, override=dict(ov)).render()
    msp.add_radius_dim(center=(cx, cy), radius=r, angle=40, dimstyle=STYLE, override=dict(ov)).render()
    return doc


class DimDialog(QDialog):
    def __init__(self, ed, parent=None):
        super().__init__(parent)
        self.ed, s = ed, ed.dim
        self.setWindowTitle("Ölçü ayarları")
        self.resize(900, 560)
        top = QHBoxLayout(self)
        left = QVBoxLayout()
        top.addLayout(left, 0)

        style_row = QFormLayout()
        self.style = QComboBox()
        self.style.addItem(MY)
        self.style.addItems(sorted((d.dxf.name for d in ed.cad.doc.dimstyles if d.dxf.name != STYLE), key=str.lower))
        self.style.setCurrentText(s.style if s.style and s.style in ed.cad.doc.dimstyles else MY)
        style_row.addRow("Stil", self.style)
        left.addLayout(style_row)

        self.tabs = QTabWidget()
        left.addWidget(self.tabs, 1)
        self._mine = []                     # 'Ayarlarım' dışında kapanan alanlar

        def length(val):
            w = QDoubleSpinBox(); w.setDecimals(4); w.setRange(0, 1e9); w.setValue(val)
            self._mine.append(w)
            return w

        def color(val):
            w = QComboBox()
            for aci, name in COLORS:
                w.addItem(name, aci)
            i = w.findData(val)
            w.setCurrentIndex(i if i >= 0 else 0)
            self._mine.append(w)
            return w

        # --- Genel ---
        g = QWidget(); f = QFormLayout(g)
        self.scale = QSpinBox(); self.scale.setRange(1, 10000); self.scale.setValue(s.scale); self.scale.setPrefix("1 : ")
        self.unit = QComboBox(); self.unit.addItems(list(UNIT_FACTOR)); self.unit.setCurrentText(s.unit)
        self.dec = QSpinBox(); self.dec.setRange(0, 8); self.dec.setValue(s.dec)
        self.lfac = QDoubleSpinBox(); self.lfac.setDecimals(6); self.lfac.setRange(1e-9, 1e9); self.lfac.setValue(s.lfac)
        self.dsep = QComboBox(); self.dsep.addItem("Virgül  (12,5)", ","); self.dsep.addItem("Nokta  (12.5)", ".")
        self.dsep.setCurrentIndex(1 if s.dsep == "." else 0)
        self.suffix = QLineEdit(s.suffix); self.suffix.setPlaceholderText("ör.  cm")
        self.base_gap = length(s.base_gap)
        self._mine += [self.scale, self.unit, self.dec, self.lfac, self.dsep, self.suffix]
        f.addRow("Çizim ölçeği", self.scale)
        f.addRow("Çizim birimi", self.unit)
        f.addRow("Ondalık basamak", self.dec)
        f.addRow("Ondalık ayırıcı", self.dsep)
        f.addRow("Gösterim çarpanı", self.lfac)
        f.addRow("Sonek (değerden sonra)", self.suffix)
        f.addRow("Taban ölçü aralığı", self.base_gap)
        note = QLabel("Uzunluklar çizim biriminde. Ölçek ya da birim değişince hepsi aynı oranda güncellenir.\n"
                      "Gösterim çarpanı: mm çizimde metreyi görmek için 0,001 (0.001) yazın.")
        note.setWordWrap(True)
        f.addRow(note)
        self.tabs.addTab(g, "Genel")

        # --- Çizgiler ve uçlar ---
        g = QWidget(); f = QFormLayout(g)
        self.arrow = QComboBox(); self.arrow.setIconSize(QSize(64, 24))
        for name, label in ARROWS:
            self.arrow.addItem(arrow_icon(name), label, name)
        i = self.arrow.findData(s.arrow)
        self.arrow.setCurrentIndex(i if i >= 0 else 0)
        self._mine.append(self.arrow)
        self.arrow_size = length(s.arrow_size)
        self.ext_offset = length(s.ext_offset)
        self.ext_beyond = length(s.ext_beyond)
        self.dim_extend = length(s.dim_extend)
        self.fixed_ext = QCheckBox("Sabit uzunlukta uzantı çizgisi"); self.fixed_ext.setChecked(s.fixed_ext)
        self._mine.append(self.fixed_ext)
        self.fixed_ext_len = length(s.fixed_ext_len)
        self.clr_dim = color(s.clr_dim)
        self.clr_ext = color(s.clr_ext)
        f.addRow("Uç tipi", self.arrow)
        f.addRow("Uç boyutu", self.arrow_size)
        f.addRow("Ölçü çizgisi taşması (eğik çizgide)", self.dim_extend)
        f.addRow("Uzantı çizgisinin nesneye uzaklığı", self.ext_offset)
        f.addRow("Uzantı çizgisinin ölçü çizgisini geçmesi", self.ext_beyond)
        f.addRow(self.fixed_ext)
        f.addRow("Uzantı çizgisi uzunluğu", self.fixed_ext_len)
        f.addRow("Ölçü çizgisi rengi", self.clr_dim)
        f.addRow("Uzantı çizgisi rengi", self.clr_ext)
        self.tabs.addTab(g, "Çizgiler ve uçlar")

        # --- Yazı ---
        g = QWidget(); f = QFormLayout(g)
        self.text_h = length(s.text_h)
        self.text_pos = QComboBox()
        for key, label in (("above", "Çizginin üstünde"), ("center", "Çizginin içinde (ortada)"), ("below", "Çizginin altında")):
            self.text_pos.addItem(label, key)
        self.text_pos.setCurrentIndex(max(0, self.text_pos.findData(s.text_pos)))
        self.text_align = QComboBox()
        self.text_align.addItem("Ölçü çizgisine paralel", "aligned")
        self.text_align.addItem("Her zaman yatay", "horizontal")
        self.text_align.setCurrentIndex(max(0, self.text_align.findData(s.text_align)))
        self.text_gap = length(s.text_gap)
        self.text_style = QComboBox()
        self.text_style.addItems(sorted((st.dxf.name for st in ed.cad.doc.styles if st.dxf.name), key=str.lower))
        self.text_style.setCurrentText(s.text_style if s.text_style in ed.cad.doc.styles else "Standard")
        self.clr_text = color(s.clr_text)
        self._mine += [self.text_pos, self.text_align, self.text_style]
        f.addRow("Yazı yüksekliği", self.text_h)
        f.addRow("Yazı konumu", self.text_pos)
        f.addRow("Yazı yönü", self.text_align)
        f.addRow("Yazının çizgiden uzaklığı", self.text_gap)
        f.addRow("Yazı stili", self.text_style)
        f.addRow("Yazı rengi", self.clr_text)
        self.tabs.addTab(g, "Yazı")

        self.info = QLabel("Dosyanın kendi stilini seçerseniz bu değerler kullanılmaz; ölçüler o stille çizilir.")
        self.info.setWordWrap(True)
        left.addWidget(self.info)
        # mevcut ölçülere uygulama
        sel = [e for e in ed.selection if e.is_alive and e.dxftype() in DIM_TYPES]
        every = [e for e in ed.space if e.dxftype() in DIM_TYPES]
        self.scope = QComboBox()
        self.scope.addItem("Yalnız bundan sonra çizilecek ölçülere", "new")
        self.scope.addItem(f"Seçili ölçülere de ({len(sel)})", "selected")
        self.scope.addItem(f"Bu alandaki tüm ölçülere de ({len(every)})", "all")
        self.scope.model().item(1).setEnabled(bool(sel))
        self.scope.model().item(2).setEnabled(bool(every))
        self.scope.setCurrentIndex(1 if sel else 0)
        self._targets = {"new": [], "selected": sel, "all": every}
        scope_row = QFormLayout()
        scope_row.addRow("Uygula", self.scope)
        left.addLayout(scope_row)
        self.applied = 0                    # kabulde yeniden çizilen mevcut ölçü sayısı
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        left.addWidget(bb)

        # --- önizleme ---
        right = QVBoxLayout()
        right.addWidget(QLabel("Önizleme"))
        self.pv_scene = QGraphicsScene(self)
        self.pv_scene.setBackgroundBrush(QColor(PREVIEW_BG))
        self.pv = QGraphicsView(self.pv_scene)
        self.pv.setRenderHint(QPainter.Antialiasing)
        self.pv.setMinimumSize(380, 320)
        self.pv.setTransform(self.pv.transform().scale(1, -1))
        self.pv.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pv.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right.addWidget(self.pv, 1)
        top.addLayout(right, 1)
        self._pv_timer = QTimer(self)
        self._pv_timer.setSingleShot(True)
        self._pv_timer.setInterval(120)
        self._pv_timer.timeout.connect(self._preview)

        self._k = s.factor()
        self.scale.valueChanged.connect(self._rescale)
        self.unit.currentTextChanged.connect(self._rescale)
        self.style.currentTextChanged.connect(self._toggle)
        self.fixed_ext.toggled.connect(self._toggle)
        self.arrow.currentIndexChanged.connect(self._toggle)
        for w in self._mine:
            for sig in ("valueChanged", "currentIndexChanged", "toggled", "textChanged"):
                if hasattr(w, sig):
                    getattr(w, sig).connect(lambda *_: self._pv_timer.start())
                    break
        self._toggle()
        self._preview()

    def _rescale(self, *_):
        """Ölçek/birim değişti: tüm uzunluklar oranlarını koruyarak yeni ölçeğe taşınır."""
        k = self.scale.value() * UNIT_FACTOR[self.unit.currentText()]
        r = k / self._k if self._k else 1.0
        self._k = k
        for name in LENGTHS:
            w = getattr(self, name)
            w.setValue(w.value() * r)

    def _toggle(self, *_):
        mine = self.style.currentText() == MY
        for w in self._mine:
            w.setEnabled(mine)
        if mine:
            self.fixed_ext_len.setEnabled(self.fixed_ext.isChecked())
            self.dim_extend.setEnabled(self.arrow.currentData() in TICKS)
        self.info.setVisible(not mine)
        self._pv_timer.start()

    def settings(self):
        """Penceredeki değerlerle ayarların bir kopyası (önizleme ve kabul için)."""
        s = copy.copy(self.ed.dim)
        s.style = None if self.style.currentText() == MY else self.style.currentText()
        s.scale, s.unit, s.dec, s.lfac = self.scale.value(), self.unit.currentText(), self.dec.value(), self.lfac.value()
        for name in LENGTHS:
            setattr(s, name, getattr(self, name).value())
        s.arrow = self.arrow.currentData()
        s.text_pos, s.text_align = self.text_pos.currentData(), self.text_align.currentData()
        s.fixed_ext = self.fixed_ext.isChecked()
        s.clr_dim, s.clr_ext, s.clr_text = self.clr_dim.currentData(), self.clr_ext.currentData(), self.clr_text.currentData()
        s.dsep, s.suffix, s.text_style = self.dsep.currentData(), self.suffix.text(), self.text_style.currentText()
        return s

    def _preview(self):
        self.pv_scene.clear()
        s = self.settings()
        try:
            if s.style:                      # dosyanın stili: önizleme o stille
                doc = self._style_preview(s.style)
            else:
                doc = preview_doc(s)
            _render(doc, self.pv_scene)
        except Exception as ex:              # önizleme pencereyi bozmasın
            self.pv_scene.addText(f"Önizleme çizilemedi: {ex}").setDefaultTextColor(QColor("white"))
        r = self.pv_scene.itemsBoundingRect()
        self.pv_scene.setSceneRect(r.adjusted(-r.width() * 0.05, -r.height() * 0.05, r.width() * 0.05, r.height() * 0.05))
        self._fit()

    def _style_preview(self, name):
        import ezdxf
        src = self.ed.cad.doc.dimstyles.get(name)
        doc = ezdxf.new(setup=True)
        st = doc.dimstyles.new(name) if name not in doc.dimstyles else doc.dimstyles.get(name)
        for k, v in src.dxfattribs().items():
            if k not in ("handle", "owner", "name") and not k.endswith("_handle"):
                try:
                    st.dxf.set(k, v)
                except Exception:
                    pass
        h = float(src.dxf.get("dimtxt", 2.5) or 2.5) * float(src.dxf.get("dimscale", 1) or 1)
        msp = doc.modelspace()
        W, H = 16 * h, 8 * h
        msp.add_lwpolyline([(0, 0), (W, 0), (W, H), (0, H)], close=True)
        msp.add_linear_dim(base=(0, H + 4 * h), p1=(0, H), p2=(W, H), dimstyle=name).render()
        msp.add_linear_dim(base=(-4 * h, 0), p1=(0, 0), p2=(0, H), angle=90, dimstyle=name).render()
        return doc

    def _fit(self):
        self.pv.resetTransform()
        self.pv.scale(1, -1)
        self.pv.fitInView(self.pv_scene.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self._fit)

    def accept(self):
        s = self.settings()
        for k, v in vars(s).items():
            setattr(self.ed.dim, k, v)
        self.ed.dim.save_prefs()
        targets = self._targets.get(self.scope.currentData()) or []
        if targets:
            olds, news, failed = restyle(targets, self.ed.dim, self.ed.cad.doc)
            if olds:
                self.ed.replace(olds, news, select_new=False)          # tek adımda geri alınabilir
            self.applied = len(olds)
            msg = f"{len(olds)} ölçü yeni ayarlarla yeniden çizildi."
            if failed:
                msg += f" {failed} ölçü güncellenemedi (eski haliyle kaldı)."
            self.ed.message.emit(msg)
        super().accept()
