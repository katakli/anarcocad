"""Seçenekler penceresi: görünüm, seçim/yakalama ve kısayol ayarları. Değerler QSettings("kayin", "cad") içinde saklanır."""
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from . import snapmarks

SNAP_KINDS = snapmarks.KINDS
HATCH_LEVELS = (("Hızlı (az desen çizgisi)", 2000), ("Normal", 10000), ("Ayrıntılı", 50000), ("Tam (yavaş olabilir)", 250000))
DEFAULT_KINDS = {"uç", "orta", "merkez", "çeyrek", "ekleme", "kesişim", "nokta"}
CURSORS = (("Otomatik (zemine göre)", ""), ("Beyaz", "#ffffff"), ("Siyah", "#000000"), ("Sarı", "#ffeb3b"), ("Yeşil", "#00e676"), ("Kırmızı", "#ff5252"), ("Camgöbeği", "#18ffff"))
BACKGROUNDS = (("Koyu gri (varsayılan)", "#1b1d23"), ("Siyah", "#000000"), ("Açık gri", "#d9d9d9"), ("Beyaz", "#ffffff"))


def swatch(col):
    pm = QPixmap(16, 16)
    pm.fill(QColor(col) if col else QColor("#888888"))
    return QIcon(pm)


def st():
    return QSettings("kayin", "cad")


def saved_snap():
    """(osnap, ortho, snap_kinds) — kayıtlı varsayılanlar."""
    s = st()
    kinds = s.value("snap_kinds", None)
    kinds = DEFAULT_KINDS if kinds is None else {k for k in str(kinds).split(",") if k in SNAP_KINDS}
    return s.value("osnap", True, type=bool), s.value("ortho", False, type=bool), kinds


def apply_saved(win):
    """Açılışta/yeni belgede kayıtlı yakalama varsayılanlarını editöre ve menüye uygular."""
    ed = win.editor
    osnap, ortho, kinds = saved_snap()
    ed.osnap, ed.ortho, ed.snap_kinds = osnap, ortho, set(kinds)
    win.act_osnap.setChecked(osnap)
    win.act_ortho.setChecked(ortho)
    for k, a in win.snap_acts.items():
        a.setChecked(k in kinds)


class OptionsDialog(QDialog):
    def __init__(self, win, tab=None):
        super().__init__(win)
        self.win, self.view, self.ed = win, win.view, win.editor
        self.setWindowTitle("Seçenekler")
        self.resize(460, 420)
        root = QVBoxLayout(self)
        tabs = QTabWidget()
        root.addWidget(tabs, 1)

        # --- Görünüm
        g = QWidget(); f = QFormLayout(g)
        self.cross = QSpinBox(); self.cross.setRange(5, 100); self.cross.setSuffix(" %"); self.cross.setValue(self.view.cross_pct)
        self.cross.setToolTip("İmleç çizgilerinin ekrana oranı; %100 = ekranın dışına taşar")
        self.lw = QCheckBox("Çizgi kalınlıklarını ekranda göster"); self.lw.setChecked(self.view.lw_display)
        self.bg = self._color_combo(BACKGROUNDS, self.view.bg)
        pick = QPushButton("Renk seç…"); pick.clicked.connect(lambda: self._pick(self.bg, "Arka plan rengi"))
        row = QHBoxLayout(); row.addWidget(self.bg, 1); row.addWidget(pick)
        self.cur = self._color_combo(CURSORS, self.view.cursor_color)
        cpick = QPushButton("Renk seç…"); cpick.clicked.connect(lambda: self._pick(self.cur, "İmleç rengi"))
        crow = QHBoxLayout(); crow.addWidget(self.cur, 1); crow.addWidget(cpick)
        f.addRow("İmleç boyutu", self.cross)
        f.addRow("İmleç rengi", crow)
        f.addRow("Arka plan rengi", row)
        f.addRow("", self.lw)
        self.hatch = QComboBox()
        for name, div in HATCH_LEVELS:
            self.hatch.addItem(name, div)
        i = self.hatch.findData(self.view.hatch_div)
        if i < 0:
            self.hatch.addItem(f"Özel (1/{self.view.hatch_div})", self.view.hatch_div)
            i = self.hatch.count() - 1
        self.hatch.setCurrentIndex(i)
        self.hatch.setToolTip("Çizimin tamamı görünürken pikselden sık tarama desenleri düz dolgu olarak çizilir.\nDaha ayrıntılı seçenek desen çizgilerini daha uzaklaştırınca da gösterir ama büyük çizimde yavaşlar.")
        f.addRow("Tarama deseni ayrıntısı", self.hatch)
        tabs.addTab(g, "Görünüm")

        # --- Seçim
        s = QWidget(); f = QFormLayout(s)
        self.grip = QSpinBox(); self.grip.setRange(2, 10); self.grip.setSuffix(" px"); self.grip.setValue(self.view.grip_px)
        self.pickbox = QSpinBox(); self.pickbox.setRange(3, 20); self.pickbox.setSuffix(" px"); self.pickbox.setValue(self.view.pick_px)
        self.snapap = QSpinBox(); self.snapap.setRange(4, 30); self.snapap.setSuffix(" px"); self.snapap.setValue(self.view.snap_px)
        f.addRow("Tutamak boyutu", self.grip)
        f.addRow("Seçme kutusu (nesneye tıklama toleransı)", self.pickbox)
        f.addRow("Yakalama mesafesi", self.snapap)
        tabs.addTab(s, "Seçim")

        # --- Yakalama
        y = QWidget(); v = QVBoxLayout(y)
        self.osnap = QCheckBox("Nesne yakalama açık (F3)"); self.osnap.setChecked(self.ed.osnap)
        self.ortho = QCheckBox("Ortho açık (F8)"); self.ortho.setChecked(self.ed.ortho)
        v.addWidget(self.osnap); v.addWidget(self.ortho)
        box = QGroupBox("Yakalama türleri"); grid = QGridLayout(box)
        self.kinds = {}
        for n, k in enumerate(SNAP_KINDS):
            c = QCheckBox(f"{snapmarks.NAMES[k]}  ({snapmarks.TOKENS[k]})"); c.setIcon(snapmarks.icon(k)); c.setChecked(k in self.ed.snap_kinds)
            c.setToolTip(f"Tek seferlik kullanım için komut satırına {snapmarks.TOKENS[k]} yazın ya da Shift + sağ tık menüsünü kullanın")
            self.kinds[k] = c
            grid.addWidget(c, n // 2, n % 2)
        v.addWidget(box)
        v.addWidget(QLabel("Bu ayarlar bir sonraki açılışta da varsayılan olur.\nTek seferlik yakalama: nokta beklerken END, MID, CEN, PER, TAN… yazın ya da Shift + sağ tık."))
        v.addStretch(1)
        tabs.addTab(y, "Yakalama")

        # --- Kısayollar
        k = QWidget(); v = QVBoxLayout(k)
        v.addWidget(QLabel("Komut satırından yazılan komut kısayollarını düzenleyin."))
        b = QPushButton("Komut kısayollarını düzenle…")
        b.clicked.connect(self._aliases)
        v.addWidget(b); v.addStretch(1)
        tabs.addTab(k, "Kısayollar")

        self.tabs = tabs
        if tab:
            for i in range(tabs.count()):
                if tabs.tabText(i) == tab:
                    tabs.setCurrentIndex(i)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

    @staticmethod
    def _color_combo(presets, current):
        box = QComboBox()
        for name, col in presets:
            box.addItem(swatch(col), name, col)
        i = box.findData(current)
        if i < 0:
            box.addItem(swatch(current), f"Özel ({current})", current)
            i = box.count() - 1
        box.setCurrentIndex(i)
        return box

    def _pick(self, box, title):
        start = box.currentData() or "#ffffff"
        c = QColorDialog.getColor(QColor(start), self, title)
        if c.isValid():
            box.addItem(swatch(c.name()), f"Özel ({c.name()})", c.name())
            box.setCurrentIndex(box.count() - 1)

    def _aliases(self):
        from .aliasconfig import AliasDialog
        AliasDialog(self).exec()

    def accept(self):
        v, ed, s = self.view, self.ed, st()
        v.set_cross(self.cross.value())
        if self.lw.isChecked() != v.lw_display:
            v.set_lw_display(self.lw.isChecked())
        v.grip_px, v.pick_px, v.snap_px = self.grip.value(), self.pickbox.value(), self.snapap.value()
        s.setValue("grip_px", v.grip_px); s.setValue("pick_px", v.pick_px); s.setValue("snap_px", v.snap_px)
        v.set_hatch_detail(self.hatch.currentData())
        v.set_cursor_color(self.cur.currentData())
        if self.bg.currentData() != v.bg:
            v.set_bg(self.bg.currentData())
        kinds = {k for k, c in self.kinds.items() if c.isChecked()}
        ed.osnap, ed.ortho, ed.snap_kinds = self.osnap.isChecked(), self.ortho.isChecked(), kinds
        self.win.act_osnap.setChecked(ed.osnap)
        self.win.act_ortho.setChecked(ed.ortho)
        for k, a in self.win.snap_acts.items():
            a.setChecked(k in kinds)
        s.setValue("osnap", ed.osnap); s.setValue("ortho", ed.ortho); s.setValue("snap_kinds", ",".join(sorted(kinds)))
        v.viewport().update()
        super().accept()
