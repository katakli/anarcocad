"""Çizim görünümü: ezdxf'in Qt çizicisi, kare önbelleği (buffer) ve pan/zoom.

Sahne (yüz binlerce öğe olabilir) yalnızca gerektiğinde bir QPixmap'e çizilir.
Kaydırma/yakınlaştırma sırasında bu hazır görüntü kaydırılıp ölçeklenir; hareket
durunca (SETTLE_MS) sahne bir kez yeniden çizilir. Fare ön izlemeleri de bu
görüntünün üstüne `paint_overlay` ile ucuza çizilir."""
import copy
import math
import os
import time

from PySide6.QtCore import QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
from PySide6.QtWidgets import QGraphicsPathItem, QGraphicsScene, QGraphicsView

from .grips import GripTool
from .texttool import editable_text
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf import bbox
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
from ezdxf.addons.drawing.pyqt import CorrespondingDXFEntity, CorrespondingDXFParentStack, PyQtBackend, PyQtPlaybackBackend
from ezdxf.addons.drawing.recorder import FilledPathsRecord, PathRecord, PointsRecord, Recorder, SolidLinesRecord
from ezdxf.tools.text_layout import LayoutError

LAG = bool(os.environ.get("CAD_LAG"))   # CAD_LAG=1: kaydırma sırasında olay aralıklarını ve işleme sürelerini ölç
BG = "#1b1d23"
SETTLE_MS = 150
LW_SCREEN_SCALE = 1.4      # çizgi kalınlığı gösteriminde: 0.25 mm ≈ 1 piksel
MID_DBL_TRAVEL = 6                  # px; orta tuş çift tıkında bundan az yol: sığdır
PAN_DEBOUNCE_MS = int(os.environ.get("CAD_PAN_DEBOUNCE", 80))   # ms; tuşun basılıyken kısa süre 'bırakılıp' yeniden basılması (kontak sıçraması) kaydırmayı kesmesin


KEY_ROLE = 100      # öğenin ait olduğu üst düzey nesnenin id'si (apply_changes silerken bulur)


def _batched_lines(self, lines, properties):
    """Çizgi demetlerini (hatch deseni) tek bir yol öğesinde toplar: binlerce QGraphicsLineItem yerine tek öğe."""
    path = QPainterPath()
    n = 0
    for s, e in lines:
        if s.isclose(e):
            continue
        path.moveTo(s.x, s.y)
        path.lineTo(e.x, e.y)
        n += 1
    if n:
        item = QGraphicsPathItem(path)
        item.setPen(self._get_pen(properties))
        self._add_item(item, properties.handle)


class CadPlayBackend(PyQtPlaybackBackend):
    """Kaydedilmiş çizim (Player) için: öğeler üst düzey nesnenin tutamacıyla eşlenir."""

    def __init__(self, scene, doc):
        super().__init__(scene)
        self._db = doc.entitydb

    def set_item_data(self, item, entity_handle):
        ent = self._db.get(entity_handle)
        item.setData(KEY_ROLE, id(ent) if ent is not None else None)

    # Toplama: aynı nesneye ait, aynı kalem özellikli ardışık çizgi/yollar tek QGraphicsPathItem olur
    # (blok içindeki binlerce çizgi için binlerce öğe yerine birkaç öğe). Sıra korunur: başka türden bir
    # çizim gelince birikmiş yol önce eklenir. BATCH_MAX: bir öğe çok büyümesin (yakınlaştırınca boyama ucuz kalsın).
    BATCH_MAX = 4000

    _pend = None            # (özellikler, QPainterPath, parça sayısı)

    def _flush(self):
        pend, self._pend = self._pend, None
        if pend is not None:
            item = QGraphicsPathItem(pend[1])
            item.setPen(self._get_pen(pend[0]))
            item.setBrush(self._no_fill)
            self._add_item(item, pend[0].handle)

    def _target(self, properties):
        pend = self._pend
        if pend is None or pend[0] != properties or pend[2] >= self.BATCH_MAX:
            self._flush()
            pend = self._pend = [properties, QPainterPath(), 0]
        pend[2] += 1
        return pend[1]

    def draw_line(self, start, end, properties):
        if start.isclose(end):
            self._flush()
            return super().draw_line(start, end, properties)
        path = self._target(properties)
        path.moveTo(start.x, start.y)
        path.lineTo(end.x, end.y)

    def draw_solid_lines(self, lines, properties):
        path = None
        for s, e in lines:
            if s.isclose(e):
                continue
            if path is None:
                path = self._target(properties)
            path.moveTo(s.x, s.y)
            path.lineTo(e.x, e.y)

    def draw_path(self, path, properties):
        if len(path) == 0:
            return
        from ezdxf.npshapes import to_qpainter_path
        self._target(properties).addPath(to_qpainter_path([path]))

    def draw_point(self, pos, properties):
        self._flush()
        super().draw_point(pos, properties)

    def draw_filled_paths(self, paths, properties):
        self._flush()
        super().draw_filled_paths(paths, properties)

    def draw_filled_polygon(self, points, properties):
        self._flush()
        super().draw_filled_polygon(points, properties)

    def draw_image(self, image_data, properties):
        self._flush()
        super().draw_image(image_data, properties)

    def finalize(self):
        self._flush()
        super().finalize()


class CadBackend(PyQtBackend):
    """Canlı çizim (yeni nesneler, baskı sahnesi)."""

    def set_item_data(self, item, entity_handle):
        super().set_item_data(item, entity_handle)
        stack = item.data(CorrespondingDXFParentStack)
        item.setData(KEY_ROLE, id(stack[0] if stack else item.data(CorrespondingDXFEntity)))

    draw_solid_lines = _batched_lines


INSTANCING = not os.environ.get("CAD_NO_INSTANCING")     # CAD_NO_INSTANCING=1: blok örneklemeyi kapat (karşılaştırma için)


def _clone_record(r):
    """Kayıt (DataRecord) kopyası: deepcopy'den çok daha hızlı; geometri dizileri kopyalanır."""
    if isinstance(r, PointsRecord):
        c = PointsRecord(r.points.clone())
    elif isinstance(r, SolidLinesRecord):
        c = SolidLinesRecord(r.lines.clone())
    elif isinstance(r, PathRecord):
        c = PathRecord(r.path.clone())
    elif isinstance(r, FilledPathsRecord):
        c = FilledPathsRecord([p.clone() for p in r.paths])
    else:
        return copy.deepcopy(r)
    c.property_hash = r.property_hash
    return c


def _insert_key(insert, props):
    """Aynı çizimi veren kopyaların anahtarı: blok adı, ölçek/yansıma, doğrultu ve kopyanın içeriğe geçen
    özellikleri (0 katmanı, BYBLOCK renk/çizgi tipi/kalınlık bunlardan gelir). Yalnız konum ve dönüş farklı olabilir."""
    d = insert.dxf
    ex = d.get("extrusion", (0, 0, 1))
    return (d.name, round(d.get("xscale", 1), 9), round(d.get("yscale", 1), 9), round(d.get("zscale", 1), 9),
            tuple(round(v, 9) for v in ex), props.color, props.pen, props.layer, props.linetype_name,
            tuple(props.linetype_pattern or ()), props.linetype_scale, props.lineweight)          # saydamlık rengin içinde (#RRGGBBAA)


class CadFrontend(Frontend):
    """Genişliği 0 olan (sınırsız genişlikli) biçimli MTEXT'leri atlamak yerine düz metin olarak çizer.

    Blok örnekleme: kayıt (Recorder) arka ucunda, bir bloğun (iç içe olanlar dahil) ilk kopyası normal çizilir ve
    kaydı saklanır; aynı anahtarlı sonraki kopyalar ezdxf'e yeniden çizdirilmez, kayıt kopyalanıp
    yalnız konum/dönüş farkı kadar taşınır (bkz. _insert_key). Kırpılmış (XCLIP) ve MINSERT kopyalar normal çizilir.
    """

    def __init__(self, ctx, out, config=None, *a, **kw):
        if config is None:
            super().__init__(ctx, out, *a, **kw)
        else:
            super().__init__(ctx, out, config, *a, **kw)
        self._rec = out if INSTANCING and isinstance(out, Recorder) else None
        self._inst = {}                 # anahtar -> (ilk kopyanın matrisinin tersi, kayıtlar)
        self.inst_stats = [0, 0]        # [ezdxf ile çizilen, kayıttan kopyalanan]

    def draw_composite_entity(self, entity, properties):
        rec = self._rec
        if rec is None or entity.dxftype() != "INSERT" or entity.mcount > 1 or self.pipeline.clipping_portal.is_active:
            return super().draw_composite_entity(entity, properties)          # kırpılmış bir bloğun içindeyken de normal
        try:
            from ezdxf import xclip
            clip = xclip.XClip(entity)
            if clip.has_clipping_path and clip.is_clipping_enabled:
                return super().draw_composite_entity(entity, properties)
            m = entity.matrix44()
            key = _insert_key(entity, properties)      # ölçeğin işareti anahtarda: yansıtılmış kopya yalnız yansıtılmıştan türer
        except Exception:
            return super().draw_composite_entity(entity, properties)
        # iç içe (sanal) kopyalarda da çalışır: kayıtlar en üstteki nesnenin tutamacını taşır
        handle = getattr(self.pipeline, "_current_entity_handle", None) or entity.dxf.handle
        self.ctx.push_state(properties)
        try:
            hit = self._inst.get(key)
            if hit is not None:
                inv, recs = hit
                t = inv @ m                     # ilk kopyanın dünyasından bu kopyanın dünyasına
                out = rec.records
                for r in recs:
                    c = _clone_record(r)
                    c.handle = handle
                    c.transform_inplace(t)
                    out.append(c)
                self.inst_stats[1] += 1
            else:
                start = len(rec.records)
                self.draw_entities(entity.virtual_entities(skipped_entity_callback=self.skip_entity))
                recs = rec.records[start:]
                if recs:
                    inv = m.copy()
                    inv.inverse()
                    self._inst[key] = (inv, [_clone_record(r) for r in recs])
                self.inst_stats[0] += 1
            self.draw_entities(entity.attribs)          # nitelikler blok dışında durur: her kopyada ayrı çizilir
        finally:
            self.ctx.pop_state()

    def draw_hatch_entity(self, entity, properties, *, loops=None):
        """ezdxf hatası düzeltmesi: desen çok sık olup düz dolguya düşülünce ezdxf, desen için hesapladığı
        OCS sınırlarını WCS'ye çevirmeden dolduruyor; doğrultusu (0,0,-1) olan (yansıtılmış bloktaki) tarama
        eksi x'e düşüyordu. Burada sık desen yakalanır ve dolgu, sınırları WCS'de hesaplayan düz dolgu yolundan çizilir."""
        from ezdxf.addons.drawing.config import HatchPolicy
        from ezdxf.addons.drawing.properties import Filling
        from ezdxf.render import hatching
        f = properties.filling
        if (loops is None and entity.dxftype() == "HATCH" and f is not None and f.type == Filling.PATTERN
                and self.config.hatch_policy == HatchPolicy.NORMAL):
            lp = hatching.hatch_boundary_paths(entity, filter_text_boxes=True)
            try:
                self.draw_hatch_pattern(entity, lp, properties)
                return
            except hatching.DenseHatchingLinesError:
                properties.filling = Filling()          # düz dolgu: sınırlar WCS'de yeniden hesaplanır
        return super().draw_hatch_entity(entity, properties, loops=loops)

    def draw_complex_mtext(self, mtext, properties):
        try:
            super().draw_complex_mtext(mtext, properties)
        except LayoutError:
            self.draw_simple_mtext(mtext, properties)


def draw_to_scene(scene, doc, cfg, layout=None, entities=None, filter_func=None):
    """Çizimi sahneye örneklemeli (kayıt + toplayan oynatıcı) çizer; kaydı (Player) döndürür, başka sahnelere de
    oynatılabilir. layout: çizilecek düzen (varsayılan model); entities: yalnız bu nesneler."""
    rec = Recorder()
    fe = CadFrontend(RenderContext(doc), rec, cfg)
    if entities is not None:
        fe.draw_entities(entities)
    else:
        fe.draw_layout(layout if layout is not None else doc.modelspace(), filter_func=filter_func)
    player = rec.player()
    replay_to_scene(scene, doc, player, keep_bg=entities is not None)
    return player


def replay_to_scene(scene, doc, player, keep_bg=False):
    """Kaydı sahneye oynatır. keep_bg: sahnenin zemin rengine dokunma (draw_entities zemini kaydetmez)."""
    bg = scene.backgroundBrush()
    player.replay(CadPlayBackend(scene, doc))
    if keep_bg:
        scene.setBackgroundBrush(bg)


def extent_diag(doc):
    """Çizimin yaklaşık köşegen uzunluğu ($EXTMIN/$EXTMAX makul değilse nesnelerden)."""
    try:
        lo, hi = doc.header["$EXTMIN"], doc.header["$EXTMAX"]
        d = math.dist((lo[0], lo[1]), (hi[0], hi[1]))
        if 0 < d < 1e9:
            return d
    except Exception:
        pass
    try:
        bb = bbox.extents(doc.modelspace(), fast=True)
        if bb.has_data:
            return math.dist((bb.extmin.x, bb.extmin.y), (bb.extmax.x, bb.extmax.y))
    except Exception:
        pass
    return 0.0


def _is_viewport(e):
    try:
        return e.dxftype() == "VIEWPORT"
    except Exception:
        return False


def _no_infinite(e):
    return e.dxftype() not in ("XLINE", "RAY")


class CadView(QGraphicsView):
    cursorMoved = Signal(float, float)
    typed = Signal(str)
    panModeChanged = Signal(bool)

    def __init__(self):
        super().__init__()
        st = QSettings("kayin", "cad")
        self.bg = str(st.value("bg", BG))                  # Seçenekler: arka plan rengi
        self.cursor_color = str(st.value("cursor_color", ""))   # "" = zemine göre otomatik
        self.grip_px = int(st.value("grip_px", 4))         # tutamak yarı boyutu (piksel)
        self.pick_px = int(st.value("pick_px", 8))         # nesne seçme kutusu (piksel)
        self.snap_px = int(st.value("snap_px", 12))        # yakalama mesafesi (piksel)
        self.setScene(QGraphicsScene(self))
        self.scene().setBackgroundBrush(QColor(self.bg))
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self._pan = None
        self._buf = None          # son tam çizimin görüntüsü
        self._buf_xf = None       # o görüntünün çizildiği sahne->ekran dönüşümü
        self._dirty = True
        self._settle = QTimer(self)
        self._settle.setSingleShot(True)
        self._settle.timeout.connect(self.invalidate)
        self.lw_display = QSettings("kayin", "cad").value("lw_display", True, type=bool)
        self.hatch_div = QSettings("kayin", "cad").value("hatch_div", 10000, type=int)   # tarama deseni ayrıntısı: eşik = çizim köşegeni / hatch_div
        self._config = Configuration(background_policy=BackgroundPolicy.CUSTOM, custom_bg_color=self.bg,
                                     lineweight_scaling=LW_SCREEN_SCALE if self.lw_display else 0.0)
        self.setTransform(QTransform(1, 0, 0, -1, 0, 0))  # Y yukarı
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.BlankCursor)      # imleci kendimiz çiziyoruz (AutoCAD tarzı artı + seçim kutusu)
        self._lag = None                    # ölçüm: [son olay zamanı, olay sayısı, toplam aralık, en büyük aralık, en uzun işleme]
        self._lag_paint = 0.0
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._finish_pan)
        self._release_t = 0.0
        self._mid_travel = 0.0              # orta tuşla basılıyken alınan yol (çift tık mı, kaydırma mı)
        self.setAcceptDrops(False)          # sürüklenen dosyalar ana pencereye gitsin (orada açılır)
        self.viewport().setAcceptDrops(False)
        self._pan_mode = False              # Pan aracı: sol tuşla sürükleyerek kaydır
        self._mouse = None                  # fare konumu (görünüm koordinatı) ya da None
        try:
            self.cross_pct = int(QSettings("kayin", "cad").value("cross_pct_v2", 100))
        except (TypeError, ValueError):
            self.cross_pct = 100
        self._editor = None
        self.doc = None
        self.player = None        # (anahtar, Player): son model çiziminin kaydı (önbelleğe yazılır)
        self.layout_name = None   # None: model; aksi halde salt okunur düzen (paper space) görünümü
        self._model_scene = self.scene()
        self._layout_scene = None
        self._model_xf = None
        self._band = None         # (başlangıç, şimdiki) pencere seçimi, ekran koordinatı
        self._press = None
        self._inf_style = {}     # XLINE/RAY çizim özellikleri önbelleği (render_doc temizler)
        self._corner = None       # tıkla-tıkla seçim: ilk köşe (ekran koordinatı); ikinci tıklama pencereyi tamamlar
        self._grip_press = None   # tutamağa basıldığı ekran noktası (sürükle-bırak için)

    @property
    def editor(self):
        """Düzen görünümünde düzenleme kapalı: editor yokmuş gibi davranılır."""
        return self._editor

    @editor.setter
    def editor(self, ed):
        self._editor = ed

    def _finish_pan(self):
        """Tuş gerçekten bırakıldı (bekleme süresinde yeniden basılmadı)."""
        if LAG and self._lag and self._lag[1]:
            n, tot, mx, hand = self._lag[1], self._lag[2], self._lag[3], self._lag[4]
            print(f"[kaydırma ölçümü] {n} fare olayı | ort. aralık {tot / n:.1f} ms | EN BÜYÜK BOŞLUK {mx:.0f} ms | en uzun olay işleme {hand:.1f} ms | en uzun boyama {self._lag_paint:.1f} ms", flush=True)
        self._pan = None
        self.setCursor(Qt.OpenHandCursor if self._pan_mode else Qt.BlankCursor)
        self.invalidate()

    def set_pan_mode(self, on):
        """Pan aracını açar/kapatır (araç sürerken de kullanılabilir)."""
        if on == self._pan_mode:
            return
        self._pan_mode = on
        self._pan = None
        self.setCursor(Qt.OpenHandCursor if on else Qt.BlankCursor)
        self.panModeChanged.emit(on)
        self.viewport().update()

    def set_cross(self, pct):
        self.cross_pct = pct
        QSettings("kayin", "cad").setValue("cross_pct_v2", pct)
        self.viewport().update()

    def set_editor(self, ed):
        old = self._editor
        if old is not None and old is not ed:
            for sig, slot in ((old.changed, self.apply_changes), (old.selectionChanged, self.viewport().update),
                              (old.toolChanged, self.viewport().update), (old.toolChanged, self._drop_corner)):
                try:
                    sig.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        self._editor, self.doc = ed, ed.cad.doc
        self._corner = self._band = None
        if old is not ed:
            ed.changed.connect(self.apply_changes)
            ed.selectionChanged.connect(self.viewport().update)
            ed.toolChanged.connect(self.viewport().update)
            ed.toolChanged.connect(self._drop_corner)

    def _drop_corner(self):
        if self._corner is not None and self._editor is not None and self._editor.tool is not None and not self._editor.tool.selecting:
            self._corner = self._band = None

    # ---- çizim ----
    def apply_changes(self, added, removed):
        """Sahneyi baştan çizmeden: silinenlerin öğelerini kaldırır, eklenenleri çizip ekler."""
        sc = self.scene()
        self._inf_style.clear()
        if self.layout_name and any(_is_viewport(e) for e in list(added) + list(removed)):
            self.refresh_layout()                  # pencere eklendi/silindi/değişti: model içeriği yeniden yerleştirilir
            return
        added = [e for e in added if _no_infinite(e)]
        if removed:
            rem = {id(e) for e in removed}
            for it in sc.items():
                if it.data(KEY_ROLE) in rem:
                    sc.removeItem(it)
        if added:
            tmp = QGraphicsScene()
            CadFrontend(RenderContext(self.doc), CadBackend(tmp), self._layout_cfg() if self.layout_name else self._config).draw_entities(added)
            for it in tmp.items():
                tmp.removeItem(it)
                it.setZValue(it.zValue() + 1e6)
                sc.addItem(it)
        self.invalidate()

    def set_bg(self, color):
        """Arka plan rengi (ezdxf renkleri zemine göre uyarlanır: yeniden çizilir)."""
        self.bg = color
        QSettings("kayin", "cad").setValue("bg", color)
        self._config = self._config.with_changes(custom_bg_color=color)
        self.scene().setBackgroundBrush(QColor(color))
        if self.doc is not None:
            self.render_doc(self.doc)

    def sync_settings(self):
        """Başka bir sekmede değiştirilen görünüm ayarlarını (Seçenekler) bu görünüme de uygular; değişen yoksa bir şey yapmaz."""
        st = QSettings("kayin", "cad")
        self.grip_px = int(st.value("grip_px", self.grip_px))
        self.pick_px = int(st.value("pick_px", self.pick_px))
        self.snap_px = int(st.value("snap_px", self.snap_px))
        try:
            self.cross_pct = int(st.value("cross_pct_v2", self.cross_pct))
        except (TypeError, ValueError):
            pass
        self.cursor_color = str(st.value("cursor_color", self.cursor_color))
        self.set_hatch_detail(int(st.value("hatch_div", self.hatch_div)))
        lw = st.value("lw_display", self.lw_display, type=bool)
        if lw != self.lw_display:
            self.set_lw_display(lw)
        bg = str(st.value("bg", self.bg))
        if bg != self.bg:
            self.set_bg(bg)
        self.viewport().update()

    def set_hatch_detail(self, div):
        """Tarama deseni ayrıntısı (eşik = çizim köşegeni / div); büyük değer daha çok desen çizgisi, daha yavaş."""
        if div == self.hatch_div:
            return
        self.hatch_div = div
        QSettings("kayin", "cad").setValue("hatch_div", div)
        if getattr(self, "doc", None) is not None:
            self.render_doc(self.doc)

    def set_lw_display(self, on):
        """Çizgi kalınlıklarını ekranda göster / gizle."""
        self.lw_display = on
        QSettings("kayin", "cad").setValue("lw_display", on)
        self._config = self._config.with_changes(lineweight_scaling=LW_SCREEN_SCALE if on else 0.0)
        if getattr(self, "doc", None) is not None:
            self.render_doc(self.doc)

    def render_doc(self, doc, cached=None):
        """Belgeyi yeniden çizer; mevcut yakınlaştırma/konum korunur.
        cached: (anahtar, Player) — aynı ayarlarla önceden kaydedilmiş çizim varsa ezdxf'i yeniden çalıştırmadan oynatılır."""
        self.doc = doc
        self._inf_style.clear()
        scene = self._model_scene
        scene.clear()
        # Çizimin tam görünümünde piksel altına inen sıklıktaki desenler düz dolgu olarak çizilir (hız)
        self._config = self._config.with_changes(min_hatch_line_distance=max(extent_diag(doc) / self.hatch_div, 1e-4), hatching_timeout=2.0)
        rkey = (round(self._config.min_hatch_line_distance, 9), self._config.lineweight_scaling, self.bg)
        if cached is not None and cached[0] == rkey:
            player = cached[1]
        else:
            rec = Recorder()
            CadFrontend(RenderContext(doc), rec, self._config).draw_layout(doc.modelspace(), filter_func=_no_infinite)
            player = rec.player()
        player.replay(CadPlayBackend(scene, doc))
        self.player = (rkey, player)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-1e6, -1e6, 1e6, 1e6))
        if self.layout_name:
            self._build_layout()
        self.invalidate()

    # ---- düzen (paper space) ----
    def regen(self):
        """Etkin görünümü (model ya da düzen) baştan çizer; yakınlaştırma ve konum korunur."""
        if self.doc is None:
            return
        if self.layout_name is None:
            self.render_doc(self.doc)
            return
        xf = QTransform(self.transform())
        center = self.mapToScene(self.viewport().rect().center())
        self._build_layout()
        self.setScene(self._layout_scene)
        self.setTransform(xf)
        self.centerOn(center)

    def show_layout(self, name):
        """name=None: model; aksi halde düzen görünümü (yalnız izleme + yazdırma)."""
        if name == self.layout_name:
            return
        xf = QTransform(self.transform())
        center = self.mapToScene(self.viewport().rect().center())
        saved = (xf, center)
        if self.layout_name is None:
            self._model_xf = saved
        self.layout_name = name
        if name is None:
            self.setScene(self._model_scene)
            xf, center = self._model_xf or saved
            self.setTransform(xf)
            self.centerOn(center)
            self.invalidate()
            return
        self._build_layout()
        self.setScene(self._layout_scene)
        self.fit()

    def _layout_cfg(self):
        return self._config.with_changes(background_policy=BackgroundPolicy.WHITE, min_hatch_line_distance=1e-3, hatching_timeout=2.0)

    def refresh_layout(self):
        """Düzen sahnesini baştan kurar (pencere içerikleri dahil) ve görünümü korur."""
        if not self.layout_name:
            return
        xf, c = QTransform(self.transform()), self.mapToScene(self.viewport().rect().center())
        self._build_layout()
        self.setScene(self._layout_scene)
        self.setTransform(xf)
        self.centerOn(c)
        self.invalidate()

    def _build_layout(self):
        from .layouts import paper_info
        lo = self.doc.layouts.get(self.layout_name)
        sc = QGraphicsScene(self)
        sc.setBackgroundBrush(QColor(self.bg))
        cfg = self._config.with_changes(background_policy=BackgroundPolicy.WHITE, min_hatch_line_distance=1e-3, hatching_timeout=2.0)
        draw_to_scene(sc, self.doc, cfg, layout=lo)
        sc.setBackgroundBrush(QColor(self.bg))
        x0, y0, x1, y1 = paper_info(lo)["win"]
        sheet = sc.addRect(QRectF(x0, y0, x1 - x0, y1 - y0), QPen(QColor("#555"), 0), QColor("white"))
        sheet.setZValue(-1e12)
        from .layouts import attach_viewports
        mcfg = cfg.with_changes(min_hatch_line_distance=max(extent_diag(self.doc) / self.hatch_div, 1e-4))
        from .layouts import psltscale

        players = {}                       # aynı ölçekli pencereler model çizimini paylaşır (PSLTSCALE ölçeğe bağlı)

        def fill(tmp, k):
            key = round(k, 12)
            if key in players:
                replay_to_scene(tmp, self.doc, players[key])
                return
            with psltscale(self.doc, k):
                players[key] = draw_to_scene(tmp, self.doc, mcfg, filter_func=_no_infinite)
        attach_viewports(sc, lo, fill)
        sc.setSceneRect(sc.itemsBoundingRect().adjusted(-1e5, -1e5, 1e5, 1e5))
        self._layout_scene = sc

    def invalidate(self):
        """Önbellek geçersiz: bir sonraki boyamada sahne baştan çizilir."""
        self._settle.stop()
        self._dirty = True
        self.viewport().update()

    def _defer_redraw(self):
        """Etkileşim sürerken eski görüntüyü kullan, durunca yeniden çiz.
        Fare tuşu basılıyken (kaydırma) hiç yeniden çizmez: el duraksayınca arayüz donmasın; bırakınca çizilir."""
        if self._pan is not None:
            self._settle.stop()
        else:
            self._settle.start(SETTLE_MS)
        self.viewport().update()

    def _render_buffer(self):
        vp = self.viewport()
        buf = QPixmap(vp.size())
        buf.fill(QColor(self.bg))
        q = QPainter(buf)
        q.setRenderHints(self.renderHints())
        q.setTransform(self.viewportTransform())
        src = self.mapToScene(vp.rect()).boundingRect()
        self.scene().render(q, src, src, Qt.IgnoreAspectRatio)
        q.end()
        self._buf, self._buf_xf, self._dirty = buf, QTransform(self.viewportTransform()), False

    def paintEvent(self, _e):
        t0 = time.perf_counter() if LAG else 0
        self._paint(_e)
        if LAG and self._pan is not None:
            self._lag_paint = max(self._lag_paint, (time.perf_counter() - t0) * 1000)

    def _paint(self, _e):
        if self._dirty and not self._settle.isActive():
            self._render_buffer()
        p = QPainter(self.viewport())
        p.fillRect(self.viewport().rect(), QColor(self.bg))
        if self._buf is not None:
            inv, ok = self._buf_xf.inverted()
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.setTransform(inv * self.viewportTransform())
            p.drawPixmap(0, 0, self._buf)
            p.resetTransform()
        try:
            self.paint_overlay(p)
            self._paint_cursor(p)
        finally:
            p.end()

    def cursor_qcolor(self):
        if self.cursor_color:
            return QColor(self.cursor_color)
        return QColor(0, 0, 0) if QColor(self.bg).lightness() > 140 else QColor(255, 255, 255)     # açık zeminde siyah imleç

    def set_cursor_color(self, color):
        self.cursor_color = color or ""
        QSettings("kayin", "cad").setValue("cursor_color", self.cursor_color)
        self.viewport().update()

    def _paint_cursor(self, p):
        """AutoCAD tarzı imleç: artı çizgileri + (nokta beklenmiyorsa) ortada seçim kutusu."""
        if self._mouse is None or self._pan is not None or self._pan_mode:
            return
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(self.cursor_qcolor(), 1))
        x, y = round(self._mouse.x()), round(self._mouse.y())
        w = self.viewport().width()
        half = max(w, self.viewport().height()) + 2 if self.cross_pct >= 100 else max(8, int(self.cross_pct / 200 * w))
        p.drawLine(x - half, y, x + half, y)
        p.drawLine(x, y - half, x, y + half)
        ed = self.editor
        if ed is None or ed.tool is None or ed.tool.selecting:
            p.setRenderHint(QPainter.Antialiasing, True)
            p.drawEllipse(QPointF(x, y), 4.5, 4.5)

    def _poly(self, pts):
        xf = self.viewportTransform()
        return QPolygonF([xf.map(QPointF(x, y)) for x, y in pts])

    @staticmethod
    def _sane(c):
        """Ekran koordinatı çizilebilir aralıkta mı (çok yakınlaştırmada tutamaklar 32 bit sınırını aşabilir)."""
        return abs(c.x()) < 1e6 and abs(c.y()) < 1e6

    def _box(self, p, c, r):
        if self._sane(c):
            p.drawRect(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))

    def paint_overlay(self, p):
        ed = self.editor
        if ed is None:
            return
        p.setRenderHint(QPainter.Antialiasing)
        xf = self.viewportTransform()
        from . import infinite
        infinite.draw(self, p, ed)
        # seçili nesneler
        p.setPen(QPen(QColor("#4fc3f7"), 2.2))
        p.setBrush(Qt.NoBrush)
        for e in ed.selection:
            ent = ed.index.geo.get(id(e))
            if ent and id(e) not in ed.index.infinite:
                for pts in ent[1].lines:
                    p.drawPolyline(self._poly(pts))
        # tutamaçlar
        p.setBrush(Qt.NoBrush)
        if ed.tool is None:
            for g in ed.get_grips():
                c = xf.map(QPointF(g.pt[0], g.pt[1]))
                hover = g is ed.hover_grip
                p.setPen(QPen(QColor("#ffffff" if hover else "#0d47a1"), 1))
                p.setBrush(QColor("#ff9800" if hover else "#2979ff"))
                self._box(p, c, self.grip_px)
        elif isinstance(ed.tool, GripTool):
            c = xf.map(QPointF(*ed.tool.grip.pt))
            p.setPen(QPen(QColor("#ffffff"), 1))
            p.setBrush(QColor("#f44336"))
            self._box(p, c, self.grip_px)
        if ed.sel_mode is not None and ed.sel_mode["pts"]:
            p.setPen(QPen(QColor("#ff7043"), 1.4, Qt.DashLine))
            pts = ed.sel_mode["pts"] + [ed.cursor]
            if ed.sel_mode["mode"] != "F":
                pts = pts + [pts[0]]
            p.drawPolyline(self._poly(pts))
        # araç ön izlemesi
        if ed.tool is not None:
            pen = QPen(QColor("#ffd54f"), 1.4, Qt.DashLine)
            p.setPen(pen)
            for pts in ed.tool_preview(ed.cursor):
                p.drawPolyline(self._poly(pts))
            for o, _u in ed.acq_ext:                       # edinilen uç noktalar: küçük artı
                c = xf.map(QPointF(*o))
                if self._sane(c):
                    p.setPen(QPen(QColor("#00e676"), 1.5))
                    p.drawLine(QPointF(c.x() - 4, c.y()), QPointF(c.x() + 4, c.y()))
                    p.drawLine(QPointF(c.x(), c.y() - 4), QPointF(c.x(), c.y() + 4))
            if ed.snap_guide:
                a, b = xf.map(QPointF(*ed.snap_guide[0])), xf.map(QPointF(*ed.snap_guide[1]))
                if self._sane(a) and self._sane(b):
                    p.setPen(QPen(QColor("#00e676"), 1, Qt.DotLine))
                    p.drawLine(a, b)
            hit = ed.snap_hit
            if hit:
                c = xf.map(QPointF(hit[0], hit[1]))
                p.setPen(QPen(QColor("#00e676"), 2))
                if self._sane(c):
                    from .snapmarks import draw_marker
                    draw_marker(p, hit[2], c.x(), c.y(), 6)
                    p.drawText(QPointF(c.x() + 10, c.y() - 8), hit[2])
        # pencere seçimi
        if self._band:
            a, b = self._band
            crossing = b.x() < a.x()
            col = QColor("#66bb6a" if crossing else "#42a5f5")
            p.setPen(QPen(col, 1, Qt.DashLine if crossing else Qt.SolidLine))
            fill = QColor(col)
            fill.setAlpha(40)
            p.setBrush(fill)
            p.drawRect(QRectF(a, b).normalized())

    def _world(self, pos):
        q = self.mapToScene(pos.toPoint())
        return (q.x(), q.y())

    def _snapped(self, pos):
        ed = self.editor
        ed.scale = abs(self.transform().m11())
        ed.raw = self._world(pos)
        ap = self.snap_px / ed.scale
        return ed.snap(self._world(pos), ap)

    def keyPressEvent(self, e):
        ed, k = self.editor, e.key()
        if ed is None:
            return super().keyPressEvent(e)
        if self._pan_mode and k in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.set_pan_mode(False)
        elif k == Qt.Key_Escape:
            ed.cancel()
            self._band = self._corner = None
        elif k == Qt.Key_Space and (e.modifiers() & Qt.ShiftModifier) and ed.sel_mode is None:       # Shift+Boşluk: imleç altındaki nesneler arasında döngü
            pt = self._world(self.mapFromGlobal(QCursor.pos()))
            hit = ed.cycle_pick(pt, self.pick_px / abs(self.transform().m11()))
            if hit is not None:
                ed.set_selection([hit], add=False)
        elif k == Qt.Key_Delete and ed.tool is None:
            ed.erase(list(ed.selection))
        elif k in (Qt.Key_Return, Qt.Key_Enter) or (k == Qt.Key_Space and not e.modifiers()
                                                    and not (ed.tool and ed.tool.text_input)):
            ed.handle_text("")
        elif k == Qt.Key_F3:
            ed.osnap = not ed.osnap
            ed.message.emit(f"Nesne yakalama: {'AÇIK' if ed.osnap else 'KAPALI'}")
            ed.modesChanged.emit()
        elif k == Qt.Key_F8:
            ed.ortho = not ed.ortho
            ed.message.emit(f"Ortho: {'AÇIK' if ed.ortho else 'KAPALI'}")
            ed.modesChanged.emit()
        elif e.text() and e.text().isprintable() and not (e.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
            self.typed.emit(e.text())
        else:
            return super().keyPressEvent(e)
        self.viewport().update()

    # ---- gezinme ----
    def content_rect(self):
        if self.layout_name:
            from .layouts import paper_info
            x0, y0, x1, y1 = paper_info(self.doc.layouts.get(self.layout_name))["win"]
            return QRectF(x0, y0, x1 - x0, y1 - y0)
        return self.scene().itemsBoundingRect()

    def push_view(self):
        """Önceki görünüm (ZP) için geçerli görünümü saklar."""
        self._view_hist = getattr(self, "_view_hist", [])
        self._view_hist.append((QTransform(self.transform()), self.mapToScene(self.viewport().rect().center())))
        del self._view_hist[:-20]

    def zoom_prev(self):
        h = getattr(self, "_view_hist", [])
        if not h:
            return False
        xf, c = h.pop()
        self.setTransform(xf)
        self.centerOn(c)
        self.invalidate()
        return True

    def zoom_rect(self, x0, y0, x1, y1):
        self.push_view()
        vp = self.viewport().rect()
        s = 0.98 * min(vp.width() / max(x1 - x0, 1e-12), vp.height() / max(y1 - y0, 1e-12))
        self.setTransform(QTransform(s, 0, 0, -s, 0, 0))
        self.centerOn((x0 + x1) / 2, (y0 + y1) / 2)
        self.invalidate()

    def fit(self):
        self.push_view()
        r = self.content_rect()
        if r.isEmpty():
            self.setTransform(QTransform(1, 0, 0, -1, 0, 0))
            self.centerOn(0, 0)
        else:
            vp = self.viewport().rect()
            s = 0.92 * min(vp.width() / r.width(), vp.height() / r.height())
            self.setTransform(QTransform(s, 0, 0, -s, 0, 0))
            self.centerOn(r.center())
        self.invalidate()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._defer_redraw()

    def wheelEvent(self, e):
        if LAG:
            print(f"[tekerlek] t={time.perf_counter() % 1000:.3f}s  delta={e.angleDelta().y()}  fazı={e.phase().name}", flush=True)
        f = 1.25 if e.angleDelta().y() > 0 else 0.8
        if not 1e-7 < abs(self.transform().m11()) * f < 1e7:       # aşırı yakınlaştırma/uzaklaştırmada ekran koordinatları taşar
            return
        before = self.mapToScene(e.position().toPoint())
        self.scale(f, f)
        after = self.mapToScene(e.position().toPoint())
        self.translate(after.x() - before.x(), after.y() - before.y())
        self._defer_redraw()

    def leaveEvent(self, e):
        self._mouse = None
        self.viewport().update()
        super().leaveEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MiddleButton:
            # orta tuşa çift tık: sığdır. Kaydırırken tuşun kontak sıçraması da çift tık gibi gelebilir:
            # fare yol aldıysa bu bir kaydırmanın devamıdır, sığdırma yapılmaz.
            if self._mid_travel <= MID_DBL_TRAVEL:
                self._debounce.stop()
                self._finish_pan()
                self.fit()
            else:
                self.mousePressEvent(e)
            return
        ed = self.editor
        if e.button() == Qt.LeftButton and ed and ed.tool is None:
            p = self._world(e.position())
            tol = 10.0 / max(ed.scale, 1e-12)
            ed.ensure_index()
            for ent, g in ed.index.query((p[0] - tol, p[1] - tol, p[0] + tol, p[1] + tol)):
                if editable_text(ent) and ed._selectable(ent) and g.distance(p) <= tol:
                    ed.edit_text(ent)
                    return
        super().mouseDoubleClickEvent(e)

    def mousePressEvent(self, e):
        if LAG:
            self._lag_t = time.perf_counter()
            print(f"[basıldı] t={self._lag_t % 1000:.3f}s  tuş={e.button().name}  orta tuş basılı mı={bool(e.buttons() & Qt.MiddleButton)}  kaynak={e.source().name}", flush=True)
        self.setFocus()
        ed = self.editor
        if self._debounce.isActive() and (e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and (self._pan_mode or e.modifiers() & Qt.ControlModifier))):
            self._debounce.stop()
            self._pan = e.position()      # kaydırma kesintisiz sürer
            if LAG:
                print(f"[tuş boşluğu] bırakılıp {(time.perf_counter() - self._release_t) * 1000:.0f} ms sonra yeniden basıldı → kaydırma sürdürüldü", flush=True)
            return
        if e.button() == Qt.LeftButton and (self._pan_mode or e.modifiers() & Qt.ControlModifier):   # Pan aracı ya da Ctrl + sol tuş
            self._pan = e.position()
            self.setCursor(Qt.ClosedHandCursor)
            self._lag, self._lag_paint = [0, 0, 0.0, 0.0, 0.0], 0.0
            return
        if e.button() == Qt.MiddleButton:
            self._pan = e.position()
            self._mid_travel = 0.0
            self.setCursor(Qt.ClosedHandCursor)
            self._lag, self._lag_paint = [0, 0, 0.0, 0.0, 0.0], 0.0
        elif e.button() == Qt.RightButton and self._pan_mode:
            self.set_pan_mode(False)
        elif e.button() == Qt.RightButton and ed and ed.tool is not None and (e.modifiers() & Qt.ShiftModifier):
            self._snap_menu(e.globalPosition().toPoint())
        elif e.button() == Qt.RightButton and ed and self._corner is not None:
            self._corner = self._band = None        # sağ tık: başlamış pencere seçimini iptal et
        elif e.button() == Qt.RightButton and ed:
            ed.handle_text("")        # komut aktifse Enter; değilse son komutu tekrarla
        elif e.button() == Qt.LeftButton and ed and ed.sel_mode is not None:       # çit / çokgen noktası
            ed.sel_mode_point(self._world(e.position()))
        elif e.button() == Qt.LeftButton and ed and self._corner is not None:      # ikinci köşe: pencereyi tamamla
            a, b = self._corner, e.position()
            self._corner, self._band = None, None
            if (b - a).manhattanLength() > 4:
                (x0, y0), (x1, y1) = self._world(a), self._world(b)
                add = bool(e.modifiers() & Qt.ShiftModifier) or ed.tool is not None
                ed.set_selection(ed.select_window((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), crossing=b.x() < a.x()), add=add)
        elif e.button() == Qt.LeftButton and ed:
            grip = ed.grip_at(self._world(e.position()), (self.grip_px + 5.0) / abs(self.transform().m11())) if ed.tool is None else None
            if grip is not None:
                ed.start_grip(grip)                 # tutamağı sıcak yap; sürükleyip bırak ya da tekrar tıkla
                self._grip_press = e.position()
            elif ed.tool is not None and not ed.tool.selecting:
                ed.point_input(self._snapped(e.position()))
                ed.snap_override = None
                ed.clear_acquired()
            else:
                self._press = e.position()
                self._band = None
        self.viewport().update()

    def _snap_menu(self, pos):
        """Shift + sağ tık: bir sonraki nokta için tek seferlik yakalama türü (AutoCAD'deki gibi)."""
        from PySide6.QtWidgets import QMenu
        from . import snapmarks
        m = QMenu(self)
        for k in snapmarks.KINDS:
            a = m.addAction(snapmarks.icon(k), f"{snapmarks.NAMES[k]}  ({snapmarks.TOKENS[k]})")
            a.setData(k)
        m.addSeparator()
        m.addAction("Yok (yakalama kapalı)").setData("-")
        pick = m.exec(pos)
        if pick is not None and self.editor is not None:
            self.editor.set_snap_override(pick.data())
        self.viewport().update()

    def mouseMoveEvent(self, e):
        t0 = time.perf_counter() if LAG else 0
        self._move(e)
        if LAG and self._pan is not None and self._lag:
            now = time.perf_counter()
            gap = (t0 - self._lag[0]) * 1000 if self._lag[0] else 0
            L = self._lag
            L[0], L[1], L[2], L[3], L[4] = now, L[1] + 1, L[2] + gap, max(L[3], gap), max(L[4], (now - t0) * 1000)

    def _move(self, e):
        ed = self.editor
        self._mouse = e.position()
        self.viewport().update()
        if ed:
            x, y = self._snapped(e.position())
            ed.cursor = (x, y)
            self.cursorMoved.emit(x, y)
            if ed.tool is None:
                hg = ed.grip_at(self._world(e.position()), (self.grip_px + 5.0) / abs(self.transform().m11())) if ed.selection else None
                if hg is not ed.hover_grip:
                    ed.hover_grip = hg
                    self.viewport().update()
            if self._press is not None and (e.position() - self._press).manhattanLength() > 4:
                self._band = (self._press, e.position())
            elif self._corner is not None:
                self._band = (self._corner, e.position())
            if ed.tool or self._band:
                self.viewport().update()
        if self._pan is not None:
            d = e.position() - self._pan
            self._pan = e.position()
            self._mid_travel += d.manhattanLength()
            t = self.transform()
            self.translate(d.x() / t.m11(), d.y() / t.m22())
            self._defer_redraw()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if LAG:
            now = time.perf_counter()
            print(f"[bırakıldı] t={now % 1000:.3f}s  tuş={e.button().name}  basılı kalma={(now - getattr(self, '_lag_t', now)) * 1000:.0f} ms  orta tuş basılı mı={bool(e.buttons() & Qt.MiddleButton)}", flush=True)
        if (e.button() == Qt.MiddleButton or e.button() == Qt.LeftButton) and self._pan is not None:
            self._release_t = time.perf_counter()
            self._debounce.start(PAN_DEBOUNCE_MS)   # gerçek bırakma mı, kontak sıçraması mı: kısa bekle
        elif e.button() == Qt.LeftButton and self._grip_press is not None and self.editor:
            moved = (e.position() - self._grip_press).manhattanLength() > 4
            self._grip_press = None
            if moved and isinstance(self.editor.tool, GripTool):      # sürükle-bırak: bırakılan yere uygula
                self.editor.tool.on_point(self._snapped(e.position()))
            self.viewport().update()
        elif e.button() == Qt.LeftButton and self._press is not None and self.editor:
            ed, add = self.editor, bool(e.modifiers() & Qt.ShiftModifier) or (self.editor.tool is not None)
            if self._band:
                a, b = self._band
                (x0, y0), (x1, y1) = self._world(a), self._world(b)
                rect = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
                ed.set_selection(ed.select_window(rect, crossing=b.x() < a.x()), add=add)
            else:
                pt = self._world(e.position())
                tol = self.pick_px / abs(self.transform().m11())
                hit = ed.cycle_pick(pt, tol) if (e.modifiers() & Qt.AltModifier) else ed.pick(pt, tol)
                if hit is not None:
                    ed.set_selection([hit], add=add)
                else:
                    if not add:
                        ed.clear_selection()
                    self._corner = e.position()     # boş yere tıklandı: pencere seçimi başlar, ikinci tıklamayla biter
            self._press, self._band = None, None
            if self._corner is not None:
                self._band = (self._corner, self._corner)
            self.viewport().update()
