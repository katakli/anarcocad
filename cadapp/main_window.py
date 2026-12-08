import shutil
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QDockWidget, QFileDialog, QLabel, QMainWindow,
                               QMessageBox, QStackedWidget, QTabBar, QToolBar, QVBoxLayout, QWidget)

from . import aliasconfig, icons, oda, options
from .options import OptionsDialog
from .aliasconfig import AliasDialog
from .cmdline import CommandLine
from . import warmup
from .busy import BusyBox
from .document import CACHE_MIN_SECONDS, CadDocument
from .dimdialog import DimDialog
from .editor import Editor
from .layers import LayerPanel
from .linetypedialog import LinetypeDialog
from .propbar import PropBar
from .attribs import AttdefDialog, AttribDialog
from .textdialog import StyleDialog, TextDialog
from .printdialog import PICK, PrintDialog
from .printing import PrintSettings
from .view import CadView

DIM_TOOLS = (("&Lineer (yatay/dikey, zincirli)  (DLI)", "dim"), ("&Hizalı  (DAL)", "dimaligned"),
             ("&Yarıçap  (DRA)", "dimradius"), ("&Çap  (DDI)", "dimdiameter"), ("&Açı  (DAN)", "dimangular"), ("&Taban çizgili  (DBA)", "dimbaseline"),
             ("&Koordinat  (DOR)", "dimordinate"), ("Yay &boyu  (DAR)", "dimarc"), ("Ölçü ara&lığı  (DSP)", "dimspace"),
             ("&Kırık yarıçap  (DJO)", "dimjogged"), ("Ölçü kop&ukluğu  (DIMBREAK)", "dimbreak"))

MODIFY_TOOLS = (("&Taşı  (M)", "move"), ("&Kopyala  (CO)", "copy"), ("&Döndür  (RO)", "rotate"),
                ("Öl&çekle  (SC)", "scale"), ("&Aynala  (MI)", "mirror"), ("&Ötele  (O)", "offset"),
                ("K&ırp  (TR)", "trim"), ("&Uzat  (EX)", "extend"), ("&Parçala  (X)", "explode"),
                ("&Gerdir  (S)", "stretch"), ("Köşe yuvar&la  (F)", "fillet"), ("Pa&h  (CHA)", "chamfer"),
                ("&Dizi  (AR)", "array"), ("Ko&par  (BR)", "break"), ("&Birleştir  (J)", "join"), ("Özellik a&ktar  (MA)", "matchprop"))

OPEN_FILTER = "Çizim dosyaları (*.dwg *.dxf);;Tüm dosyalar (*)"


class DocTab:
    """Açık bir belge: belge, kendi görünümü ve editörleri (model + düzenler)."""
    _next = 1

    def __init__(self, cad, view):
        self.id = DocTab._next
        DocTab._next += 1
        self.cad, self.view = cad, view
        self.model_editor = self.editor = None
        self.layout_editors = {}
        self.needs_fit = True                  # görünüm gerçek boyutuna kavuşunca ilk kez sığdırılır


class DocTabBar(QTabBar):
    """Belge sekmeleri: orta tuşla kapatılır."""

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton:
            i = self.tabAt(e.position().toPoint())
            if i >= 0:
                self.tabCloseRequested.emit(i)
                return
        super().mouseReleaseEvent(e)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        aliasconfig.load()                       # kullanıcı kısayolları
        self._docs = {}                          # DocTab.id -> DocTab
        self._shown = None                       # etkin belge
        self.cmd = CommandLine()
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.doc_tabs = DocTabBar()
        self.doc_tabs.setDocumentMode(True)
        self.doc_tabs.setTabsClosable(True)
        self.doc_tabs.setMovable(True)
        self.doc_tabs.setExpanding(False)
        self.doc_tabs.setElideMode(Qt.ElideMiddle)
        self.doc_tabs.currentChanged.connect(self._doc_changed)
        self.doc_tabs.tabCloseRequested.connect(self._close_doc)
        lay.addWidget(self.doc_tabs)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.tabs = QTabBar()
        self.tabs.setShape(QTabBar.RoundedSouth)
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        lay.addWidget(self.tabs)
        lay.addWidget(self.cmd)
        self.setCentralWidget(box)
        self.cmd.edit.space_enter = lambda: not (self.editor and self.editor.tool and self.editor.tool.text_input)
        self.cmd.submitted.connect(self._submitted)
        self.cmd.escaped.connect(self._escaped)
        self.layer_box = QComboBox()
        self.layer_box.setMinimumWidth(180)
        self.layer_box.activated.connect(lambda _i: self.editor and self._layer_picked(self.layer_box.currentText()))
        self.layers = LayerPanel()
        self.layers.setMinimumWidth(390)
        self.layers.layerEdited.connect(self._layers_edited)
        self.layers.layerCurrent.connect(self._set_current_layer)
        self.layers.used = self._layer_used
        self.props = PropBar(self)
        self.props.moreLinetypes.connect(lambda: self._dialog("linetypes"))
        dock = QDockWidget("Katmanlar", self)
        dock.setWidget(self.layers)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self.coord = QLabel("X: –   Y: –")
        self.statusBar().addPermanentWidget(self.coord)
        self.oda_label = QLabel()
        self.oda_label.setCursor(Qt.PointingHandCursor)
        self.oda_label.mousePressEvent = lambda _e: self._oda_dialog()
        self.statusBar().addPermanentWidget(self.oda_label)
        self.layers.layerToggled.connect(self._layer_toggled)
        self._menus()
        self.setAcceptDrops(True)                # dosya sürükle-bırak: açar
        self.statusBar().addPermanentWidget(self.feedback_btn)      # en sağda
        self._toolbar()
        self._snap_statusbar()
        self.resize(1280, 800)
        self.load(CadDocument.new())

    # ---- etkin belge (sekme) ----
    @property
    def cad(self):
        return self._shown.cad if self._shown else None

    @property
    def view(self):
        return self._shown.view if self._shown else None

    @property
    def editor(self):
        return self._shown.editor if self._shown else None

    @editor.setter
    def editor(self, ed):
        self._shown.editor = ed

    @property
    def model_editor(self):
        return self._shown.model_editor if self._shown else None

    @property
    def layout_editors(self):
        return self._shown.layout_editors if self._shown else {}

    # ---- menü ----
    def _act(self, menu, text, slot, key=None):
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        a.triggered.connect(slot)
        menu.addAction(a)
        return a

    def _menus(self):
        m = self.menuBar().addMenu("&Dosya")
        self._act(m, "&Yeni", self.on_new, QKeySequence.New)
        self._act(m, "&Aç…", self.on_open, QKeySequence.Open)
        self._act(m, "Sekmeyi &kapat", lambda: self._close_doc(self.doc_tabs.currentIndex()), QKeySequence.Close)
        self.recent_menu = m.addMenu("Son &dosyalar")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        m.addSeparator()
        self._act(m, "&Kaydet", self.on_save, QKeySequence.Save)
        self._act(m, "&Farklı kaydet…", self.on_save_as, QKeySequence.SaveAs)
        m.addSeparator()
        self._act(m, "DWG &desteği (ODA)…", self._oda_dialog)
        self._act(m, "&Yazdır…", self._print, QKeySequence.Print)
        self._act(m, "SVG / PNG olarak &dışa aktar…", self._export_image)
        self._act(m, "&Toplu PDF (düzenler)…  (PUBLISH)", lambda: self._dialog("publish"))
        self._act(m, "PDF'ten çizgi &al…  (PDFIMPORT)", lambda: self.editor.start_tool("pdfimport"))
        m.addSeparator()
        self._act(m, "Çı&k", self.close, QKeySequence.Quit)
        d = self.menuBar().addMenu("&Düzenle")
        self._act(d, "&Geri al", lambda: self.editor.undo(), QKeySequence.Undo)
        self._act(d, "&Yinele", lambda: self.editor.redo(), QKeySequence.Redo)
        d.addSeparator()
        self._act(d, "&Hepsini seç", self._select_all, QKeySequence.SelectAll)
        self._act(d, "Seçili &sil", lambda: self.editor.start_tool("erase"))
        c = self.menuBar().addMenu("&Çiz")
        for name, cmd in (("Ç&izgi", "line"), ("&Polilin", "pline"), ("&Dikdörtgen", "rect"),
                          ("D&aire", "circle"), ("&Yay (3 nokta)", "arc"),
                          ("Ço&kgen  (POL)", "polygon"), ("&Elips  (EL)", "ellipse"), ("&Nokta  (PO)", "point"), ("&Tarama  (H)", "hatch"), ("&Spline  (SPL)", "spline"), ("Le&ader  (LE)", "leader"), ("Çoklu leader  (MLD)", "mleader"), ("&Yardımcı doğru  (XL)", "xline"), ("&Işın  (RAY)", "ray"),
                          ("Ha&lka  (DO)", "donut"), ("Re&vizyon bulutu  (REVCLOUD)", "revcloud"), ("&Maske  (WIPEOUT)", "wipeout"), ("&Sınır  (BO)", "boundary"), ("&Degrade tarama  (GD)", "gradient")):
            self._act(c, name, lambda _=False, k=cmd: self.editor.start_tool(k))
        c.addSeparator()
        self._act(c, "Çoklu leader &stili…  (MLS)", lambda: self._dialog("mleader_style"))
        self._act(c, "Çoklu leader &hizala  (MLA)", lambda: self.editor.start_tool("mleaderalign"))
        self._act(c, "Çoklu leader &topla  (MLC)", lambda: self.editor.start_tool("mleadercollect"))
        self._act(c, "&Yazı (tek satır)  (DT)", lambda: self.editor.start_tool("text"))
        self._act(c, "Çok satırlı &yazı  (MT)", lambda: self.editor.start_tool("mtext"))
        mm = self.menuBar().addMenu("&Değiştir")
        for name, cmd in MODIFY_TOOLS:
            self._act(mm, name, lambda _=False, k=cmd: self.editor.start_tool(k))
        mm.addSeparator()
        self._act(mm, "Yazıyı dü&zenle  (DDEDIT)", lambda: self.editor.start_tool("textedit"))
        am = self.menuBar().addMenu("&Araçlar")
        for name, cmd in (("&Hızlı seç…  (QS)", "qselect"), ("&Benzerini seç  (SS)", "selsimilar"), ("Nesneleri &gizle  (GIZLE)", "hide"),
                          ("Nesneleri &izole et  (ISO)", "isolate"), ("Gizlileri g&öster  (UNISO)", "unisolate"),
                          ("&Uzat/kısalt  (LEN)", "lengthen"), ("&Çakışanları sil  (OV)", "overkill")):
            self._act(am, name, lambda _=False, k=cmd: self.editor.run_command(k))
        am.addSeparator()
        self._act(am, "&Komut dosyası çalıştır…  (SCRIPT)", lambda: self._dialog("script_run"))
        am.addSeparator()
        lm = am.addMenu("&Katman araçları")
        for name, cmd in (("Seçilenin katmanını &izole et  (LAYISO)", "layiso"), ("İzole etmeyi geri al  (LAYUNISO)", "layuniso"),
                          ("Seçilenin katmanını &kapat  (LAYOFF)", "layoff"), ("Seçilenin katmanını &dondur  (LAYFRZ)", "layfrz"),
                          ("Seçilenin katmanını k&ilitle  (LAYLCK)", "laylck"), ("Tüm kilitleri aç  (LAYULK)", "layulk"),
                          ("Tüm katmanları aç  (LAYON)", "layon"), ("Tüm katmanları çöz  (LAYTHW)", "laythw"),
                          ("Nesneleri başka nesnenin katmanına taşı  (LAYMCH)", "laymch"), ("Nesnenin katmanını geçerli yap  (LAYMCUR)", "laymcur"),
                          ("Nesneleri geçerli katmana taşı  (LAYCUR)", "laycur"), ("Katmanları birleştir  (LAYMRG)", "laymrg")):
            self._act(lm, name, lambda _=False, k=cmd: self.editor.run_command(k))
        lm.addSeparator()
        self._act(lm, "Katman &durumları…  (LAS)", lambda: self._dialog("layerstate"))
        am.addSeparator()
        top = self._act(am, "Örtüşenlerde &üstteki nesneyi seç", lambda checked: setattr(self.editor, "pick_top", checked))
        top.setCheckable(True)
        self._act(am, "Seçim &döngüsü: Alt+tık ya da Shift+Boşluk", lambda: self.cmd.log("Aynı yere tekrar Alt+tıklayın ya da Shift+Boşluk: imleç altındaki nesneler sırayla seçilir. Çit için F, çokgen için WP / CP yazın."))
        om = self.menuBar().addMenu("Ö&lçü")
        for name, cmd in DIM_TOOLS:
            self._act(om, name, lambda _=False, k=cmd: self.editor.start_tool(k))
        om.addSeparator()
        self._act(om, "Ölçü &ayarları…", self._dim_settings)
        qm = self.menuBar().addMenu("&Sorgu")
        for name, cmd in (("&Mesafe  (DI)", "dist"), ("&Alan  (AA)", "area"), ("&Nesne bilgisi  (LI)", "list"), ("&Koordinat  (ID)", "id")):
            self._act(qm, name, lambda _=False, k=cmd: self.editor.start_tool(k))
        fm = self.menuBar().addMenu("Bi&çim")
        self._act(fm, "&Yazı stilleri…", lambda: self._dialog("textstyle"))
        self._act(fm, "&Çizgi tipleri…", lambda: self._dialog("linetypes"))
        self._act(fm, "&Komut kısayolları…", lambda: AliasDialog(self).exec())
        self._act(fm, "&Seçenekler…  (OP)", lambda: self._dialog("options"))
        self.act_lw = self._act(fm, "Çizgi &kalınlığını ekranda göster", lambda checked: self.view.set_lw_display(checked))
        self.act_lw.setCheckable(True)
        self.act_lw.setChecked(QSettings("kayin", "cad").value("lw_display", True, type=bool))
        bm = self.menuBar().addMenu("&Blok")
        self._act(bm, "Blok &oluştur", lambda: self.editor.start_tool("block"))
        self._act(bm, "Blok &ekle", lambda: self.editor.start_tool("insert"))
        bm.addSeparator()
        self._act(bm, "&Tablo (formüllü)  (TBL)", lambda: self.editor.start_tool("table"))
        self._act(bm, "Tabloyu düze&nle  (TBD)", lambda: self.editor.start_tool("tableedit"))
        self._act(bm, "Excel/CSV'ye &bağlı tablo  (DL)", lambda: self.editor.start_tool("datalink"))
        self._act(bm, "Bağlı tabloları &güncelle  (DLU)", lambda: self.editor.start_tool("datalinkupdate"))
        self._act(bm, "Blok &verisi çıkar  (EATTEXT)…", lambda: self._dialog("extract_dialog"))
        bm.addSeparator()
        self._act(bm, "Bloğu &dosyaya yaz  (WB)", lambda: self.editor.start_tool("wblock"))
        self._act(bm, "Blok &kitaplığı…  (BL)", lambda: self._dialog("block_library"))
        bm.addSeparator()
        self._act(bm, "Bloğu &yerinde düzenle  (REFEDIT)", lambda: self.editor.start_tool("refedit"))
        self._act(bm, "Blok düzenlemeyi &kapat  (REFCLOSE)", lambda: self.editor.start_tool("refclose"))
        bm.addSeparator()
        self._act(bm, "&Dış referans bağla  (XA)", lambda: self.editor.start_tool("xattach"))
        self._act(bm, "Dış referans &yöneticisi  (XR)", lambda: self._dialog("xref_manager"))
        bm.addSeparator()
        self._act(bm, "&Nitelik tanımla  (ATT)", lambda: self.editor.start_tool("attdef"))
        self._act(bm, "Nitelikleri blokla e&şitle  (ATTSYNC)", lambda: self.editor.start_tool("attsync"))
        self._act(bm, "Nitelikleri / yazıyı dü&zenle  (ATE)", lambda: self.editor.start_tool("textedit"))
        self.snap_acts = {}
        sm = self.menuBar().addMenu("&Yakalama")
        from . import snapmarks
        for kind in snapmarks.KINDS:
            a = self._act(sm, f"{snapmarks.NAMES[kind]}  ({snapmarks.TOKENS[kind]})", lambda checked, k=kind: self._snap_kind(k, checked))
            a.setIcon(snapmarks.icon(kind))
            a.setCheckable(True)
            a.setChecked(kind in options.DEFAULT_KINDS)
            self.snap_acts[kind] = a
        sm.addSeparator()
        self._act(sm, "Hepsini seç", lambda: self._snap_all(True))
        self._act(sm, "Hiçbirini seçme", lambda: self._snap_all(False))
        one = sm.addMenu("Bir sonraki nokta için (tek seferlik)")
        for kind in snapmarks.KINDS:
            a = self._act(one, f"{snapmarks.NAMES[kind]}  ({snapmarks.TOKENS[kind]})", lambda _=False, k=kind: self.editor.set_snap_override(k) if self.editor.tool else None)
            a.setIcon(snapmarks.icon(kind))
        sm.addSeparator()
        self._act(sm, "Yakalama &ayarları…", lambda: OptionsDialog(self, "Yakalama").exec())
        v = self.menuBar().addMenu("&Görünüm")
        self._act(v, "Tümünü &sığdır", lambda: self.view.fit(), "F")
        self._act(v, "&Yeniden oluştur  (RE)", lambda: self._regen(False))
        self._act(v, "Tümünü yeniden &oluştur  (REA)", lambda: self._regen(True))
        nxt = self._act(v, "&Sonraki sekme", lambda: self._step_doc(1))
        nxt.setShortcuts([QKeySequence("Ctrl+Tab"), QKeySequence("Ctrl+PgDown")])
        prv = self._act(v, "Ö&nceki sekme", lambda: self._step_doc(-1))
        prv.setShortcuts([QKeySequence("Ctrl+Shift+Tab"), QKeySequence("Ctrl+PgUp")])
        v.addSeparator()
        self._act(v, "&Pencere yakınlaştır  (ZW)", lambda: self.editor.start_tool("zoomwin"))
        self._act(v, "Ö&nceki görünüm  (ZP)", lambda: self.editor.run_command("zoomprev"))
        cs = v.addMenu("&İmleç boyutu")
        grp = QActionGroup(self)
        for pct in (5, 25, 50, 100):
            a = self._act(cs, f"%{pct}", lambda _=False, p=pct: self.view.set_cross(p))
            a.setCheckable(True)
            a.setChecked(pct == self._saved_cross())
            grp.addAction(a)
        for text, attr, key in (("Nesne &yakalama", "osnap", "F3"), ("&Ortho", "ortho", "F8")):
            a = self._act(v, text, lambda checked, at=attr: setattr(self.editor, at, checked), key)
            a.setCheckable(True)
            a.setChecked(attr == "osnap")
            setattr(self, "act_" + attr, a)
        hm = self.menuBar().addMenu("&Yardım")
        self._act(hm, "&Geri bildirim gönder…", self._feedback)
        hm.addSeparator()
        self._act(hm, "AnarcoCAD &hakkında…", self._about)
        # geri bildirim: durum çubuğunun en sağında, araçlardan ayrı. Menü çubuğu köşesi KDE global menüsünde
        # (menü üst panele taşınınca) görünmüyor; durum çubuğu her sistemde pencerede kalır.
        from PySide6.QtWidgets import QToolButton
        fb = QToolButton(self)
        fb.setText("Geri bildirim")
        fb.setIcon(icons.icon("feedback"))
        fb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        fb.setAutoRaise(True)
        fb.setToolTip("Çalışmayan, eksik ya da sıkıntılı bir şeyi bize bildirin")
        fb.setStyleSheet("QToolButton { color: #2f80ed; font-weight: bold; padding: 2px 8px; }")
        fb.clicked.connect(self._feedback)
        self.feedback_btn = fb

    def _feedback(self):
        from .feedback import FeedbackDialog
        FeedbackDialog(self).exec()

    def _about(self):
        from . import __author__, __url__, __vendor__, __version__
        QMessageBox.about(self, "AnarcoCAD hakkında",
                          f"<b>AnarcoCAD {__version__}</b><br>{__vendor__} ürünüdür.<br>2B CAD — DWG/DXF çizimleri aç, çiz, düzenle, yazdır.<br><br>"
                          f"© 2026 {__vendor__}<br>Hazırlayan: {__author__}<br><a href='{__url__}'>{__url__}</a><br>Lisans: GPL-3.0-or-later<br><br>"
                          "DWG desteği için ODA File Converter ayrıca kurulur (Dosya → DWG desteği).")

    def _ico(self, tb, name, tip, fn):
        """Araç çubuğuna simgeli düğme (yazısız; ipucunda ad ve komut)."""
        act = tb.addAction(icons.icon(name), tip, fn)
        act.setToolTip(tip)
        return act

    def _toolbar(self):
        tb = QToolBar("Araçlar")
        tb.setMovable(False)
        tb.setIconSize(QSize(24, 24))
        tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.addToolBar(tb)
        self._ico(tb, "new", "Yeni  (Ctrl+N)", self.on_new)
        self._ico(tb, "open", "Aç  (Ctrl+O)", self.on_open)
        self._ico(tb, "save", "Kaydet  (Ctrl+S)", self.on_save)
        self._ico(tb, "saveas", "Farklı kaydet  (Ctrl+Shift+S)", self.on_save_as)
        tb.addSeparator()
        self.pan_act = self._ico(tb, "pan", "Kaydır  (P)\nSol tuşla sürükle; Esc / Enter / sağ tık: çık. Her zaman: Ctrl + sol tuş ya da orta tuş",
                                 lambda: self.view.set_pan_mode(not self.view._pan_mode))
        self.pan_act.setCheckable(True)
        self._ico(tb, "fit", "Sığdır  (Z)", lambda: self.view.fit())
        self._ico(tb, "print", "Yazdır  (Ctrl+P)", self._print)
        tb.addSeparator()
        for name, icon, cmd in (("Çizgi  (L)", "line", "line"), ("Polilin  (PL)", "pline", "pline"), ("Dikdörtgen  (REC)", "rect", "rect"),
                                ("Daire  (C)", "circle", "circle"), ("Yay  (A)", "arc", "arc"),
                                ("Çokgen  (POL)", "polygon", "polygon"), ("Elips  (EL)", "ellipse", "ellipse"), ("Tarama  (H)", "hatch", "hatch"), ("Spline  (SPL)", "spline", "spline"), ("Leader  (LE)", "leader", "leader"), ("Yardımcı doğru  (XL)", "xline", "xline")):
            self._ico(tb, icon, name, lambda k=cmd: self.editor.start_tool(k))
        tb.addSeparator()
        for name, cmd in MODIFY_TOOLS:
            self._ico(tb, cmd, name.replace("&", ""), lambda k=cmd: self.editor.start_tool(k))
        self._ico(tb, "erase", "Sil  (Delete)", lambda: self.editor.start_tool("erase"))
        tb.addSeparator()
        for name, cmd in (("Ölçü  (DLI)", "dim"), ("Hizalı ölçü  (DAL)", "dimaligned"), ("Yarıçap ölçüsü  (DRA)", "dimradius"),
                          ("Çap ölçüsü  (DDI)", "dimdiameter"), ("Açı ölçüsü  (DAN)", "dimangular"), ("Taban ölçü  (DBA)", "dimbaseline")):
            self._ico(tb, cmd, name, lambda k=cmd: self.editor.start_tool(k))
        self._ico(tb, "dimsettings", "Ölçü ayarları", self._dim_settings)
        tb.addSeparator()
        self._ico(tb, "block", "Blok oluştur  (B)", lambda: self.editor.start_tool("block"))
        self._ico(tb, "insert", "Blok ekle  (I)", lambda: self.editor.start_tool("insert"))
        tb.addSeparator()
        self._ico(tb, "undo", "Geri al  (Ctrl+Z)", lambda: self.editor.undo())
        self._ico(tb, "redo", "Yinele  (Ctrl+Y)", lambda: self.editor.redo())
        self.main_toolbar = tb
        self.addToolBarBreak()
        pb = self.addToolBar("Özellikler")
        pb.setMovable(False)
        pb.setIconSize(QSize(24, 24))
        pb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        pb.addWidget(QLabel(" Katman: "))
        pb.addWidget(self.layer_box)
        pb.addSeparator()
        pb.addWidget(QLabel(" Özellikler: "))
        pb.addWidget(self.props)
        pb.addSeparator()
        self._ico(pb, "text", "Tek satır yazı  (DT)", lambda: self.editor.start_tool("text"))
        self._ico(pb, "mtext", "Çok satırlı yazı  (MT)", lambda: self.editor.start_tool("mtext"))
        self._ico(pb, "attdef", "Blok niteliği tanımla  (ATT)", lambda: self.editor.start_tool("attdef"))
        self._ico(pb, "textstyle", "Yazı stilleri  (ST)", lambda: self._dialog("textstyle"))
        self._ico(pb, "linetypes", "Çizgi tipleri  (LT)", lambda: self._dialog("linetypes"))

    def _export_image(self):
        from PySide6.QtWidgets import QFileDialog
        from .exportimg import export_image
        base = str(self.cad.path.with_suffix("")) if self.cad.path else "cizim"
        path, flt = QFileDialog.getSaveFileName(self, "Dışa aktar", base + ".svg", "SVG (*.svg);;PNG (*.png)")
        if not path:
            return
        if not path.lower().endswith((".svg", ".png")):
            path += ".png" if "PNG" in flt else ".svg"
        try:
            r = export_image(self.editor, path)
        except Exception as ex:
            QMessageBox.warning(self, "Dışa aktar", f"Yazılamadı: {ex}")
            return
        self.cmd.log("Çizim boş; dışa aktarılacak bir şey yok." if r is None else f"Dışa aktarıldı: {path} ({r[0]}×{r[1]})")

    def _print(self):
        if getattr(self, "print_cfg", None) is None or self.print_cfg_doc is not self.cad:
            self.print_cfg, self.print_cfg_doc = PrintSettings(self.editor.dim.unit), self.cad
        s = self.print_cfg
        if self.view.layout_name:
            PrintDialog(self, s, self.view.layout_name).exec()
            return
        if PrintDialog(self, s).exec() == PICK:
            def picked(win):
                s.window, s.area = win, "window"
                QTimer.singleShot(0, self._print)
            self.editor.print_window_cb = picked
            self.editor.start_tool("printwin")

    def _layer_picked(self, name):
        """Nesne seçiliyse seçili nesnelerin katmanını değiştirir (AutoCAD gibi); seçim yoksa geçerli katmanı seçer."""
        ed = self.editor
        sel = [e for e in ed.selection if e.is_alive and e.dxf.get("layer", "0") != name]
        if ed.selection:
            if sel:
                ed.set_props(sel, layer=name)
            self._sync_layer_box()
        else:
            self._set_current_layer(name)

    def _sync_layer_box(self):
        ed = self.editor
        if ed is None:
            return
        sel = [e for e in ed.selection if e.is_alive]
        layers = {e.dxf.get("layer", "0") for e in sel}
        if not sel:
            self.layer_box.setCurrentText(ed.layer)
        elif len(layers) == 1:
            self.layer_box.setCurrentText(layers.pop())
        else:
            self.layer_box.setCurrentIndex(-1)

    def _set_current_layer(self, name):
        if self.editor and name in self.cad.doc.layers:
            self.editor.layer = name
            self.layer_box.setCurrentText(name)
            self.layers.load(self.cad.doc, name)

    def _layer_used(self, name):
        doc = self.cad.doc
        return any(e.dxf.get("layer", "0") == name for c in (*doc.layouts, *doc.blocks) for e in c)

    def _regen(self, everything=False):
        """REGEN / REGENALL: dizinleri ve ölçü kopukluklarını tazeler, ekranı baştan çizer.
        REGENALL bunu açık belgenin model ve tüm düzen editörlerinde yapar."""
        from .dimbreak import regen_breaks
        dt = self._shown
        if dt is None:
            return
        eds = [dt.model_editor] + list(dt.layout_editors.values()) if everything else [self.editor]
        n = 0
        for ed in eds:
            if ed is None:
                continue
            ed.index.built = False
            ed.ensure_index()
            n += regen_breaks(ed)
            ed.ensure_index()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.view.regen()
        finally:
            QApplication.restoreOverrideCursor()
        self.editor.message.emit(("Tüm düzenler" if everything else "Görünüm") + " yeniden oluşturuldu" + (f"; {n} ölçünün kopukluğu güncellendi." if n else "."))

    def _layers_edited(self):
        self.layers.load(self.cad.doc, self.editor.layer)
        self.cad.modified = True
        self._title()
        self._fill_layers()
        self.props.refill()
        self.view.render_doc(self.cad.doc)

    def _dialog(self, kind):
        ed = self.editor
        if kind == "textstyle":
            d = StyleDialog(self, ed)
            if d.exec() and d.changed:
                self.cad.modified = True
                self._title()
                self.view.render_doc(self.cad.doc)
        elif kind == "linetypes":
            before = float(self.cad.doc.header.get("$LTSCALE", 1.0)), len(self.cad.doc.linetypes)
            dlg = LinetypeDialog(self, ed)
            dlg.scaleApplied.connect(lambda: self.view.render_doc(self.cad.doc))
            if dlg.exec() or len(self.cad.doc.linetypes) != before[1]:
                self.cad.modified = True
                self._title()
                self.props.refill()
                self.view.render_doc(self.cad.doc)
        elif kind == "options":
            from .options import OptionsDialog
            OptionsDialog(self).exec()
        elif kind == "pdfimport_dialog":
            from .pdfimport import pdfimport_dialog
            pdfimport_dialog(self, ed)
        elif kind in ("regen", "regenall"):
            self._regen(kind == "regenall")
        elif kind == "publish":
            from .publish import publish_dialog
            publish_dialog(self, self.model_editor if hasattr(self, "model_editor") and self.model_editor else ed)
        elif kind == "script_run":
            from PySide6.QtWidgets import QFileDialog
            from .script import read_lines, run_lines
            path, _ = QFileDialog.getOpenFileName(self, "Komut dosyası", str(self.cad.path.parent) if self.cad.path else "", "Komut dosyası (*.scr *.txt)")
            if path:
                self.cmd.log(f"{run_lines(self, read_lines(path))} satır çalıştırıldı: {path}")
        elif kind == "table_dialog":
            from .tablo import table_dialog
            table_dialog(self, ed)
        elif kind == "datalink_dialog":
            from .tablo import datalink_dialog
            datalink_dialog(self, ed)
        elif kind == "extract_dialog":
            from .tablo import extract_dialog
            extract_dialog(self, ed)
        elif kind == "mleader_style":
            from .mleader import style_dialog
            style_dialog(self, ed)
        elif kind == "wblock_dialog":
            from .blocklib import wblock_dialog
            wblock_dialog(self, ed)
        elif kind == "block_library":
            from .blocklib import library_dialog
            library_dialog(self, ed)
        elif kind == "xattach_dialog":
            from .xref import attach_dialog
            attach_dialog(self, ed)
        elif kind == "xref_manager":
            from .xref import manager_dialog
            manager_dialog(self, ed)
            self.view.render_doc(self.cad.doc)
        elif kind == "gradient_dialog":
            from .shapes import gradient_dialog
            if not gradient_dialog(self, ed):
                ed.end_tool()
        elif kind == "layerstate":
            from .layertools import state_dialog
            state_dialog(self, ed)
        elif kind == "qselect":
            from .extras import qselect_dialog
            qselect_dialog(self, ed)
        elif kind == "hatch_dialog":
            from .drawmore import HatchDialog
            if not HatchDialog(self, ed).exec():
                ed.end_tool()
            else:
                ed.toolChanged.emit()
        elif kind == "mtext" and ed.pending is not None:
            TextDialog(self, ed, box=ed.pending).exec()
            ed.pending = None
        elif kind == "textedit_dialog" and ed.pending is not None:
            e, ed.pending = ed.pending, None
            if e.dxftype() == "INSERT":
                self._edit_attribs(e)
            elif e.dxftype() == "ATTDEF":
                self._edit_attdef(e)
            else:
                TextDialog(self, ed, entity=e).exec()
        elif kind == "attribs_insert" and ed.pending is not None:
            _k, kw, defs = ed.pending
            ed.pending = None
            d = AttribDialog(self, f"“{kw['name']}” nitelikleri", [(a.dxf.tag, a.dxf.get("prompt") or a.dxf.tag, a.dxf.get("text", "")) for a in defs])
            if d.exec():
                ed.create("insert", attribs=d.values(), **kw)

    def _edit_attribs(self, e):
        ed = self.editor
        items = [(a.dxf.tag, a.dxf.tag, a.dxf.get("text", "")) for a in e.attribs]
        d = AttribDialog(self, f"“{e.dxf.name}” nitelikleri", items)
        if d.exec():
            vals = d.values()
            n = e.copy()
            for a in n.attribs:
                if a.dxf.tag in vals:
                    a.dxf.text = vals[a.dxf.tag]
            ed.replace([e], [n])

    def _edit_attdef(self, e):
        d = AttdefDialog(self, e)
        if d.exec():
            n = e.copy()
            n.dxf.tag, n.dxf.prompt, n.dxf.text, n.dxf.height = d.tag.text().strip().upper(), d.prompt.text(), d.default.text(), d.height.value()
            self.editor.replace([e], [n])

    def _dim_settings(self):
        DimDialog(self.editor, self).exec()

    def _snap_statusbar(self):
        """Durum çubuğunda YAKALAMA (tık: aç/kapat, ok: türler menüsü) ve ORTHO düğmeleri. Menüdeki eylemlerin aynısını
        kullanır, böylece menü, F3/F8, OS komutu ve düğmeler hep aynı durumu gösterir."""
        from PySide6.QtWidgets import QMenu, QToolButton
        from . import snapmarks
        m = QMenu(self)
        m.addAction(self.act_osnap)
        m.addSeparator()
        for kind in snapmarks.KINDS:
            m.addAction(self.snap_acts[kind])
        m.addSeparator()
        m.addAction("Hepsini seç", lambda: self._snap_all(True))
        m.addAction("Hiçbirini seçme", lambda: self._snap_all(False))
        one = m.addMenu("Bir sonraki nokta için (tek seferlik)")
        for kind in snapmarks.KINDS:
            a = one.addAction(snapmarks.icon(kind), f"{snapmarks.NAMES[kind]}  ({snapmarks.TOKENS[kind]})")
            a.triggered.connect(lambda _=False, k=kind: self.editor.set_snap_override(k) if self.editor.tool else None)
        m.addSeparator()
        m.addAction("Yakalama ayarları…", lambda: OptionsDialog(self, "Yakalama").exec())
        def button(text, act, tip, menu=None):
            b = QToolButton(self)
            b.setText(text)
            b.setCheckable(True)
            b.setChecked(act.isChecked())
            b.setAutoRaise(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False: act.trigger())        # eylemin kendi işlevi çalışsın (editöre yazar)
            act.toggled.connect(b.setChecked)                       # menü / F3 / F8 / komut → düğme
            if menu is not None:
                b.setMenu(menu)
                b.setPopupMode(QToolButton.MenuButtonPopup)
            b.setStyleSheet("QToolButton { padding: 1px 6px; } QToolButton:checked { font-weight: bold; }")
            return b
        self.snap_btn = button("YAKALAMA", self.act_osnap, "Nesne yakalama aç/kapat (F3). Yandaki oka basın: yakalama türleri", m)
        self.ortho_btn = button("ORTHO", self.act_ortho, "Ortho aç/kapat (F8)")
        self.statusBar().insertPermanentWidget(0, self.ortho_btn)
        self.statusBar().insertPermanentWidget(0, self.snap_btn)

    def _sync_modes(self):
        """F3 / F8 / OS komutu sonrası menü ve durum çubuğu işaretlerini editörle eşitler."""
        ed = self.editor
        if ed is None:
            return
        self.act_osnap.setChecked(ed.osnap)
        self.act_ortho.setChecked(ed.ortho)
        for k, a in self.snap_acts.items():
            a.setChecked(k in ed.snap_kinds)

    def _snap_all(self, on):
        for k, a in self.snap_acts.items():
            a.setChecked(on)
            self._snap_kind(k, on)

    def _snap_kind(self, kind, on):
        (self.editor.snap_kinds.add if on else self.editor.snap_kinds.discard)(kind)

    def _escaped(self):
        self.editor.cancel()
        self.cmd.set_prompt(self.editor.prompt())
        self.view._band = None
        self.view.viewport().update()

    def _fill_tabs(self, silent=False):
        """Düzen sekmeleri. silent: yalnız çubuğu etkin belgenin durumuna getirir (görünüm/editör değişmez)."""
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        names = [n for n in self.cad.doc.layouts.names_in_taborder()]
        for n in names:
            self.tabs.addTab(n)
        if silent:
            self.tabs.addTab("+")
            self.tabs.setTabToolTip(self.tabs.count() - 1, "Yeni düzen")
            self.tabs.setVisible(True)
            cur = self.view.layout_name if self.view.layout_name in names else "Model"
            self.tabs.setCurrentIndex(names.index(cur) if cur in names else 0)
            self.tabs.blockSignals(False)
            return
        self.tabs.blockSignals(False)
        self.tabs.addTab("+")                      # yeni düzen
        self.tabs.setTabToolTip(self.tabs.count() - 1, "Yeni düzen")
        self.tabs.setVisible(True)
        self.tabs.setCurrentIndex(names.index("Model") if "Model" in names else 0)

    def _tab_changed(self, i):
        if i < 0 or not self.cad:
            return
        name = self.tabs.tabText(i)
        if name == "+" and i == self.tabs.count() - 1:
            self._layout_new()
            return
        if self.editor:
            self.editor.cancel()
        if name == "Model":
            self.view.show_layout(None)
            self._use_editor(self.model_editor)
            self.cmd.set_prompt("Komut:")
            self.statusBar().showMessage("")
            return
        if self.view.layout_name is None:           # modelden geliniyorsa: yeni pencerelerde gösterilecek model alanı
            r = self.view.mapToScene(self.view.viewport().rect()).boundingRect()
            self.model_editor.model_box = (r.left(), r.top(), r.right(), r.bottom())
        self.view.show_layout(name)
        led = self._layout_editor(name)
        led.model_box = self.model_editor.model_box
        self._use_editor(led)
        self.cmd.set_prompt("Komut:")
        self.statusBar().showMessage(f"Düzen “{name}”: PENCERE ile model penceresi ekleyin, PENOLCEK ile ölçeği değiştirin; çizim araçları kâğıt üzerinde çalışır.", 8000)

    def _tab_menu(self, pos):
        from PySide6.QtWidgets import QMenu
        i = self.tabs.tabAt(pos)
        name = self.tabs.tabText(i) if i >= 0 else ""
        m = QMenu(self)
        m.addAction("Yeni düzen…", self._layout_new)
        if name and name not in ("Model", "+"):
            m.addAction("Sayfa ayarları…", lambda: self._layout_setup(name))
            m.addAction("Yeniden adlandır…", lambda: self._layout_rename(name))
            m.addAction("Sil", lambda: self._layout_delete(name))
        m.exec(self.tabs.mapToGlobal(pos))

    def _layout_names(self):
        return [n for n in self.cad.doc.layouts.names_in_taborder()]

    def _select_tab(self, name):
        self._fill_tabs()
        names = self._layout_names()
        if name in names:
            self.tabs.setCurrentIndex(names.index(name))

    def _layouts_changed(self, select=None):
        """Düzen yapısı değişti (işlem ya da geri al/yinele): düzen editörleri atılır, sekmeler yenilenir."""
        self.layout_editors.clear()
        self.cad.modified = True
        self._title()
        self.view.show_layout(None)
        self._use_editor(self.model_editor)
        self._select_tab(select if select in self._layout_names() else "Model")

    def _layout_op(self, do, undo, select_after=None, select_undo=None):
        """Geri alınabilir düzen işlemi: do() uygulanır; model editörünün geri al yığınına işlenir."""
        do()
        self.model_editor.push_hook(lambda: (undo(), self._layouts_changed(select_undo)), lambda: (do(), self._layouts_changed(select_after)))
        self._layouts_changed(select_after)

    def _layout_new(self):
        from . import layouts, printing
        from .layoutdialog import LayoutDialog
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(max(self.tabs.count() - 2, 0))
        self.tabs.blockSignals(False)
        n = len([x for x in self._layout_names() if x != "Model"]) + 1
        d = LayoutDialog(self, self._layout_names(), name=f"Düzen{n}", paper="A3")
        if not d.exec():
            self._select_tab(self.tabs.tabText(self.tabs.currentIndex()))
            return
        name, paper, landscape, scale = d.result_values()
        doc, box = self.cad.doc, printing.extents(self.model_editor)
        state = {}

        def do():
            if "snap" in state:
                layouts.restore_layout(doc, name, state["snap"])
            else:
                state["snap"] = layouts.snapshot(layouts.new_layout(doc, name, paper, landscape, box, scale))

        self._layout_op(do, lambda: doc.layouts.delete(name), name, None)

    def _layout_setup(self, name):
        from . import layouts, printing
        from .layoutdialog import LayoutDialog, current_paper
        doc = self.cad.doc
        lo = doc.layouts.get(name)
        paper, landscape = current_paper(lo)
        d = LayoutDialog(self, self._layout_names(), name=name, paper=paper, landscape=landscape, creating=False)
        d.name.setEnabled(False)
        if not d.exec():
            return
        _n, paper, landscape, scale = d.result_values()
        w, h = layouts.PAPERS[paper]
        if landscape != (w >= h):
            w, h = h, w
        before = layouts.snapshot(lo)
        box = printing.extents(self.model_editor)

        def do():
            lo = doc.layouts.get(name)
            for e in list(lo):
                if e.dxftype() == "VIEWPORT":
                    lo.delete_entity(e)
            lo.page_setup(size=(w, h), margins=(0, 0, 0, 0), units="mm")
            layouts.add_default_viewport(lo, (w, h), box, scale)

        def undo():
            layouts.restore_into(doc.layouts.get(name), before)

        self._layout_op(do, undo, name, name)

    def _layout_rename(self, name):
        from PySide6.QtWidgets import QInputDialog
        new, ok = QInputDialog.getText(self, "Düzeni yeniden adlandır", "Yeni ad:", text=name)
        new = new.strip()
        if not ok or not new or new == name:
            return
        if new.lower() in {n.lower() for n in self._layout_names()}:
            QMessageBox.warning(self, "Yeniden adlandır", "Bu adda bir düzen var.")
            return
        self._layout_op(lambda: self.cad.doc.layouts.rename(name, new), lambda: self.cad.doc.layouts.rename(new, name), new, name)

    def _layout_delete(self, name):
        from . import layouts
        if QMessageBox.question(self, "Düzeni sil", f"“{name}” düzeni silinsin mi? (Geri alınabilir)") != QMessageBox.Yes:
            return
        doc = self.cad.doc
        snap = layouts.snapshot(doc.layouts.get(name))
        self._layout_op(lambda: doc.layouts.delete(name), lambda: layouts.restore_layout(doc, name, snap), None, name)

    def _submitted(self, text):
        self.editor.handle_text(text)
        self.cmd.set_prompt(self.editor.prompt())
        self.view.viewport().update()

    def _select_all(self):
        self.editor.ensure_index()
        self.editor.set_selection([e for e, _ in self.editor.index.geo.values() if self.editor._selectable(e)])

    # ---- belge ----
    def load(self, cad):
        """Belgeyi etkin sekmenin yerine koyar (açık sekme yoksa yenisini açar)."""
        return self._add_doc(cad, replace=self._shown)

    def add_document(self, cad):
        """Belgeyi yeni sekmede açar; etkin sekme dokunulmamış boş 'Adsız' ise onun yerine geçer."""
        cur = self._shown
        blank = (cur is not None and cur.cad.path is None and not cur.cad.modified
                 and not cur.model_editor._undo and not cur.layout_editors)
        return self._add_doc(cad, replace=cur if blank else None)

    def _index_of(self, dt):
        for i in range(self.doc_tabs.count()):
            if self.doc_tabs.tabData(i) == dt.id:
                return i
        return -1

    def _add_doc(self, cad, replace=None):
        view = CadView()
        self.stack.addWidget(view)
        view.setGeometry(self.stack.rect())
        dt = DocTab(cad, view)
        dt.model_editor = dt.editor = ed = Editor(cad)
        self._docs[dt.id] = dt
        view.typed.connect(self.cmd.focus_with)
        view.cursorMoved.connect(lambda x, y, v=view: self.coord.setText(f"X: {x:,.2f}   Y: {y:,.2f}") if v is self.view else None)
        view.panModeChanged.connect(lambda on, v=view: self.pan_act.setChecked(on) if v is self.view else None)
        self._wire(ed)
        osnap, ortho, kinds = options.saved_snap()
        ed.osnap, ed.ortho, ed.snap_kinds = osnap, ortho, set(kinds)
        view.show_layout(None)
        view.set_editor(ed)
        from . import xref
        if xref.xref_blocks(cad.doc):                        # dış referansların gösterim içeriğini yükle
            for msg in xref.resolve_all(cad):
                self.cmd.log(msg)
            cad.render = None                                # önbellekteki çizim kaydı xref içeriğini içermez
        view.render_doc(cad.doc, cad.render)
        at = self._index_of(replace) if replace is not None else -1
        self.doc_tabs.blockSignals(True)               # addTab ilk sekmeyi veri atanmadan etkin yapar; elle göster
        idx = self.doc_tabs.insertTab(at, cad.name) if at >= 0 else self.doc_tabs.addTab(cad.name)
        self.doc_tabs.setTabData(idx, dt.id)
        self.doc_tabs.setCurrentIndex(idx)
        self.doc_tabs.blockSignals(False)
        self._show_doc(dt)
        if replace is not None:
            self.doc_tabs.removeTab(self._index_of(replace))
            self._dispose(replace)
        self._title()
        self._oda_status()
        if cad.notes:
            self.statusBar().showMessage("  ".join(cad.notes), 8000)
        return dt

    def _dispose(self, dt):
        if dt.editor is not None:
            dt.editor.cancel()
        self.stack.removeWidget(dt.view)
        dt.view.setParent(None)
        dt.view.deleteLater()
        self._docs.pop(dt.id, None)
        if self._shown is dt:
            self._shown = None

    def _doc_changed(self, i):
        dt = self._docs.get(self.doc_tabs.tabData(i)) if i >= 0 else None
        if dt is not None and dt is not self._shown:
            self._show_doc(dt)

    def _show_doc(self, dt):
        prev = self._shown
        if prev is not None and prev is not dt and prev.editor is not None:
            prev.editor.cancel()
        self._shown = dt
        self.stack.setCurrentWidget(dt.view)
        if dt.needs_fit:                               # gerçek boyut belli olunca sığdır (yığın henüz yerleşmemiş olabilir)
            self.centralWidget().layout().activate()
            dt.view.fit()
            dt.needs_fit = False
        dt.view.sync_settings()
        ed = dt.editor
        self._fill_tabs(silent=True)
        self.layers.load(dt.cad.doc, ed.layer)
        self._fill_layers()
        self.props.refill()
        self.props.sync()
        self._sync_layer_box()
        self.act_osnap.setChecked(ed.osnap)
        self.act_ortho.setChecked(ed.ortho)
        for k, a in self.snap_acts.items():
            a.setChecked(k in ed.snap_kinds)
        self.act_lw.setChecked(dt.view.lw_display)
        self.cmd.set_prompt(ed.prompt() or "Komut:")
        self.statusBar().clearMessage()
        self._sel_status()
        self._title()
        dt.view.setFocus()

    def _step_doc(self, d):
        n = self.doc_tabs.count()
        if n > 1:
            self.doc_tabs.setCurrentIndex((self.doc_tabs.currentIndex() + d) % n)

    def _close_doc(self, i):
        dt = self._docs.get(self.doc_tabs.tabData(i)) if i >= 0 else None
        if dt is None:
            return
        if dt.cad.modified:
            self.doc_tabs.setCurrentIndex(i)           # Kaydet bu belge üzerinde çalışsın
            if not self._confirm_discard():
                return
        if self.doc_tabs.count() == 1:                 # son sekme: boş bir belgeyle değişir
            self._add_doc(CadDocument.new(), replace=dt)
            return
        self.doc_tabs.removeTab(self._index_of(dt))
        self._dispose(dt)

    def _saved_cross(self):
        try:
            return int(QSettings("kayin", "cad").value("cross_pct_v2", 100))
        except (TypeError, ValueError):
            return 100

    def _wire(self, ed):
        """Editörün sinyallerini pencereye bağlar; yalnız o an etkin editör için tepki verilir."""
        def g(fn):
            return lambda *a: fn(*a) if ed is self.editor else None
        ed.changed.connect(lambda *_: self._title())
        ed.selectionChanged.connect(g(self._sel_status))
        ed.toolChanged.connect(g(lambda: self.cmd.set_prompt(ed.prompt())))
        ed.message.connect(self.cmd.log)
        ed.fitRequested.connect(g(lambda *a: self.view.fit()))
        ed.zoomWindowRequested.connect(g(lambda *a: self.view.zoom_rect(*a)))
        ed.zoomPrevRequested.connect(g(lambda: self.view.zoom_prev() or ed.message.emit("Önceki görünüm yok.")))
        ed.dimSettingsRequested.connect(g(self._dim_settings))
        ed.printRequested.connect(g(self._print))
        ed.dialogRequested.connect(g(self._dialog))
        ed.selectionChanged.connect(g(self.props.sync))
        ed.selectionChanged.connect(g(self._sync_layer_box))
        ed.changed.connect(g(lambda *_: self._sync_layer_box()))
        ed.panRequested.connect(g(lambda: self.view.set_pan_mode(True)))
        ed.layersChanged.connect(g(self._layers_edited))
        ed.modesChanged.connect(g(self._sync_modes))

    def _layout_editor(self, name):
        """Düzen (paper space) için düzenleyici: kendi geri al yığını ve kâğıda uygun yazı/ölçü boyutları vardır."""
        ed = self.layout_editors.get(name)
        if ed is None:
            m = self.model_editor
            ed = Editor(self.cad, space=self.cad.doc.layouts.get(name))
            ed.dim.scale, ed.dim.unit = 1, "mm"
            ed.dim.resize()
            ed.text.height = ed.dim.text_h
            ed.osnap, ed.ortho, ed.snap_kinds = m.osnap, m.ortho, set(m.snap_kinds)
            ed.layer = m.layer
            self.layout_editors[name] = ed
            self._wire(ed)
        return ed

    def _use_editor(self, ed):
        if ed is self.editor:
            return
        if self.editor is not None:
            self.editor.cancel()
        self.editor = ed
        self.view.set_editor(ed)
        self.props.sync()
        self._sync_layer_box()
        self.act_osnap.setChecked(ed.osnap)
        self.act_ortho.setChecked(ed.ortho)
        for k, a in self.snap_acts.items():
            a.setChecked(k in ed.snap_kinds)
        self.cmd.set_prompt(ed.prompt() or "Komut:")

    def _fill_layers(self):
        self.layer_box.clear()
        self.layer_box.addItems(sorted((l.dxf.name for l in self.cad.doc.layers), key=str.lower))
        self.layer_box.setCurrentText(self.editor.layer)

    def _sel_status(self):
        n = len(self.editor.selection)
        self.statusBar().showMessage(f"{n} nesne seçili" if n else "", 0)

    def _title(self):
        if self.cad is None:
            return
        self.setWindowTitle(f"{self.cad.name}{' *' if self.cad.modified else ''} — CAD")
        for i in range(self.doc_tabs.count()):
            d = self._docs.get(self.doc_tabs.tabData(i))
            if d is not None:
                self.doc_tabs.setTabText(i, d.cad.name.replace("&", "&&") + (" *" if d.cad.modified else ""))
                self.doc_tabs.setTabToolTip(i, str(d.cad.path) if d.cad.path else "Kaydedilmemiş yeni çizim")

    def _oda_status(self):
        p = oda.find_converter()
        self.oda_label.setText("DWG: hazır" if p else "DWG: ODA bulunamadı (yalnız DXF) — ayarlamak için tıklayın")
        self.oda_label.setToolTip(p or "ODA File Converter kurulu değil; tıklayınca kurulum yardımı açılır.")

    def _oda_dialog(self):
        from .odadialog import OdaDialog
        OdaDialog(self).exec()
        self._oda_status()

    def _ensure_oda(self, why):
        """DWG işlemi için ODA yoksa kurulum yardımını açar; sonunda hazırsa True."""
        if oda.find_converter():
            return True
        if QMessageBox.question(self, "ODA File Converter gerekli",
                                f"{why}\n\nODA File Converter bulunamadı. Kurulum yardımı açılsın mı?") == QMessageBox.Yes:
            self._oda_dialog()
        return bool(oda.find_converter())

    def _layer_toggled(self, name, on):
        layer = self.cad.doc.layers.get(name)
        layer.on() if on else layer.off()
        self.cad.modified = True
        self._title()
        self.view.render_doc(self.cad.doc)

    def _confirm_discard(self):
        if not self.cad.modified:
            return True
        r = QMessageBox.question(self, "Kaydedilmemiş değişiklik",
                                 f"“{self.cad.name}” kaydedilmedi. Kaydedilsin mi?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.on_save()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        for i in range(self.doc_tabs.count()):
            dt = self._docs.get(self.doc_tabs.tabData(i))
            if dt is not None and dt.cad.modified:
                self.doc_tabs.setCurrentIndex(i)
                if not self._confirm_discard():
                    e.ignore()
                    return
        e.accept()

    # ---- dosya işlemleri ----
    def on_new(self):
        self._add_doc(CadDocument.new())

    def on_open(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Çizim aç", "", OPEN_FILTER)
        for path in paths:
            self.open_path(path)

    # ---- sürükle-bırak ----
    @staticmethod
    def _dropped(e):
        """Bırakılan yerel .dwg/.dxf dosyaları."""
        md = e.mimeData()
        if not md.hasUrls():
            return []
        return [u.toLocalFile() for u in md.urls()
                if u.isLocalFile() and u.toLocalFile().lower().endswith((".dwg", ".dxf"))]

    def dragEnterEvent(self, e):
        if self._dropped(e):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        self.dragEnterEvent(e)

    def dropEvent(self, e):
        paths = self._dropped(e)
        if not paths:
            e.ignore()
            return
        e.acceptProposedAction()
        self.activateWindow()
        # dosya yöneticisi bırakmanın bitmesini beklemesin: açmayı olaydan sonra yap
        QTimer.singleShot(0, lambda: [self.open_path(p) for p in paths])

    def _fill_recent(self):
        self.recent_menu.clear()
        items = warmup.recent_files()
        for p in items:
            a = self.recent_menu.addAction(Path(p).name)
            a.setToolTip(p)
            a.setStatusTip(p)
            a.triggered.connect(lambda _=False, p=p: self._open_recent(p))
        if items:
            self.recent_menu.addSeparator()
            self.recent_menu.addAction("Listeyi temizle").triggered.connect(warmup.clear_recent)
        else:
            self.recent_menu.addAction("(boş)").setEnabled(False)

    def _open_recent(self, path):
        self.open_path(path)

    def _find_open(self, path):
        try:
            want = Path(path).resolve()
        except OSError:
            return None
        for i in range(self.doc_tabs.count()):
            d = self._docs.get(self.doc_tabs.tabData(i))
            if d is not None and d.cad.path is not None:
                try:
                    if d.cad.path.resolve() == want:
                        return i
                except OSError:
                    pass
        return None

    def _ask_open_again(self, name):
        """Dosya zaten açık: True dönerse yine de yeni sekmede açılır."""
        box = QMessageBox(QMessageBox.Information, "Dosya zaten açık", f"“{name}” zaten açık.", parent=self)
        ok = box.addButton("Tamam", QMessageBox.AcceptRole)
        again = box.addButton("Yine de aç", QMessageBox.ActionRole)
        box.setDefaultButton(ok)
        box.exec()
        return box.clickedButton() is again

    def handle_remote(self, paths):
        """Başka bir AnarcoCAD başlatılınca (dosya yöneticisi vb.) dosyalar bu pencerede sekme olarak açılır."""
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        QApplication.alert(self)
        for p in paths:
            self.open_path(p)

    def open_path(self, path, force=False):
        """Dosyayı yeni sekmede açar. Zaten açıksa bildirir; 'Yine de aç' denirse (ya da force) ikinci sekmede açar."""
        i = self._find_open(path)
        if i is not None and not force:
            if not self._ask_open_again(Path(path).name):
                self.doc_tabs.setCurrentIndex(i)
                return
        if str(path).lower().endswith(".dwg") and not self._ensure_oda("DWG dosyasını açmak için gerekli. (DXF dosyaları ODA olmadan açılır.)"):
            return
        if str(path).lower().endswith(".dwg"):
            warmup.stop_worker()                    # arka plan ısıtıcısı ODA çalıştırıyorsa ikisi çakışmasın
        box = BusyBox(self, Path(path).name)
        try:
            cad = CadDocument.open(path, progress=box.say, tick=box.tick)
            box.say("Çiziliyor…")
            box.cancel_btn.hide()                   # çizim aşaması bölünemez
            self.add_document(cad)
        except oda.OdaCancelled:
            box.close()
            self.statusBar().showMessage(f"Açma iptal edildi: {Path(path).name}", 5000)
            return
        except Exception as ex:
            box.close()
            QMessageBox.critical(self, "Açılamadı", f"{Path(path).name}\n\n{ex}")
            return
        box.close()
        warmup.add_recent(path)
        if cad.cache_key and cad.load_seconds >= CACHE_MIN_SECONDS:
            QTimer.singleShot(300, lambda: self._store_cache(cad))

    def _store_cache(self, cad):
        """Yavaş açılan dosyayı hızlı yeniden açılış için önbelleğe yazar (kullanıcı henüz dokunmadıysa)."""
        if cad is self.cad and not cad.modified and not self.editor._undo:
            cad.store_cache(self.view.player)

    def on_save(self):
        if self.cad.path is None:
            return self.on_save_as()
        return self._save_to(self.cad.path)

    def on_save_as(self):
        start = str(self.cad.path or "Adsız.dwg")
        path, flt = QFileDialog.getSaveFileName(self, "Farklı kaydet", start,
                                                "AutoCAD DWG 2018 (*.dwg);;AutoCAD DXF (*.dxf)")
        if not path:
            return False
        suffix = ".dxf" if "dxf" in flt.lower() else ".dwg"
        if Path(path).suffix.lower() not in (".dwg", ".dxf"):
            path += suffix
        return self._save_to(Path(path))

    def _refedit_open(self):
        """Herhangi bir editörde blok yerinde düzenleniyorsa uyarır (geçici nesneler dosyaya yazılmasın)."""
        from .refedit import active
        dt = self._shown
        eds = [dt.model_editor] + list(dt.layout_editors.values()) if dt else []
        if any(active(e) for e in eds):
            QMessageBox.information(self, "Kaydet", "Bir blok yerinde düzenleniyor. Önce REFCLOSE ile kaydedin ya da vazgeçin.")
            return True
        return False

    def _save_to(self, path):
        if self._refedit_open():
            return False
        if path.suffix.lower() == ".dxf":
            return self._save_dxf(path)
        return self._save_dwg(path)

    def _saved(self, path):
        """Kayıt dosyanın değişme zamanını yeniler, eski önbellek geçersiz olur: yenisini arka planda hazırla."""
        warmup.add_recent(path)
        QTimer.singleShot(1500, lambda: warmup.spawn([path]))

    def _save_dxf(self, path):
        try:
            self.cad.save_dxf(path)
        except Exception as ex:
            QMessageBox.critical(self, "Kaydedilemedi", str(ex))
            return False
        self._title()
        self._saved(path)
        self.statusBar().showMessage(f"Kaydedildi: {path}", 5000)
        return True

    def _save_dwg(self, path):
        if not self._ensure_oda("DWG olarak kaydetmek için gerekli. (DXF olarak da kaydedebilirsiniz.)"):
            return False
        warmup.stop_worker()
        box = BusyBox(self, path.name, "DWG yazılıyor ve doğrulanıyor (ODA)…")
        tmp = None
        try:
            tmp, dwg, problems = self.cad.prepare_dwg(box.tick)
        except oda.OdaCancelled:
            box.close()
            self.statusBar().showMessage("DWG kaydı iptal edildi; dosya değiştirilmedi.", 6000)
            return False
        except Exception as ex:
            box.close()
            QMessageBox.critical(self, "DWG üretilemedi", f"{ex}\n\nDXF olarak kaydetmeyi deneyin.")
            return False
        box.close()
        try:
            if not problems:
                self.cad.commit_dwg(dwg, path)
                self._title()
                self._saved(path)
                self.statusBar().showMessage(f"DWG kaydedildi ve doğrulandı: {path}", 6000)
                return True
            box = QMessageBox(QMessageBox.Warning, "DWG güvenilir değil",
                              "Üretilen DWG geri okunduğunda şu farklar bulundu:\n\n• " + "\n• ".join(problems)
                              + "\n\nKarşı tarafa DXF göndermeniz daha güvenli olur.", parent=self)
            b_dxf = box.addButton("DXF olarak kaydet", QMessageBox.AcceptRole)
            b_dwg = box.addButton("Yine de DWG yaz", QMessageBox.DestructiveRole)
            box.addButton("Vazgeç", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is b_dxf:
                return self._save_dxf(path.with_suffix(".dxf"))
            if box.clickedButton() is b_dwg:
                self.cad.commit_dwg(dwg, path)
                self._title()
                self._saved(path)
                return True
            return False
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
