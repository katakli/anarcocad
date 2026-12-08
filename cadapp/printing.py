"""Yazdırma: kâğıt yerleşimi (ölçek/sığdır), baskı sahnesi ve QPrinter/QImage'a çizim."""
import math

from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QImage, QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QGraphicsScene
from ezdxf.addons.drawing import RenderContext
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration

PAPERS = {"A4": (210, 297), "A3": (297, 420), "A2": (420, 594), "A1": (594, 841), "A0": (841, 1189)}
UNIT_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}          # 1 çizim birimi kaç mm
SCALES = ["1:1", "1:2", "1:5", "1:10", "1:20", "1:25", "1:50", "1:75", "1:100", "1:200", "1:250", "1:500", "1:1000", "1:2000"]


class PrintSettings:
    def __init__(self, unit="mm"):
        self.printer = None          # None: PDF dosyası; aksi halde yazıcı adı
        self.paper = "A3"
        self.orient = "auto"         # auto / landscape / portrait
        self.margin = 10.0           # mm
        self.area = "window"         # window / extents / view
        self.window = None           # (x0, y0, x1, y1) çizim birimi
        self.scale = "fit"           # "fit" ya da "1:N"
        self.unit = unit
        self.mono = True             # siyah-beyaz
        self.weights = True          # çizgi kalınlıklarını kullan
        self.pens = None             # PenTable ya da None


def parse_scale(text):
    """'1:50' → 50.0, 'fit'/bozuk → None."""
    try:
        a, b = text.replace(" ", "").split(":")
        a, b = float(a), float(b)
        return b / a if a > 0 and b > 0 else None
    except ValueError:
        return None


def layout(win, s):
    """Pencere + ayarlardan kâğıt yerleşimi (mm). win: (x0, y0, x1, y1) çizim birimi.
    Dönen sözlük: page (W, H), k (mm/çizim birimi), origin (çizimin sol-alt köşesinin kâğıttaki mm konumu, alttan ölçülü),
    n (etkin ölçek paydası), fits."""
    w, h = max(win[2] - win[0], 1e-9), max(win[3] - win[1], 1e-9)
    a, b = PAPERS[s.paper]
    landscape = (w >= h) if s.orient == "auto" else s.orient == "landscape"
    W, H = (b, a) if landscape else (a, b)
    pw, ph = W - 2 * s.margin, H - 2 * s.margin
    n = parse_scale(s.scale) if s.scale != "fit" else None
    if n is None:
        k = min(pw / w, ph / h)
        n = UNIT_MM[s.unit] / k
    else:
        k = UNIT_MM[s.unit] / n
    ox, oy = s.margin + (pw - w * k) / 2, s.margin + (ph - h * k) / 2
    return {"page": (W, H), "k": k, "origin": (ox, oy), "n": n, "size_mm": (w * k, h * k),
            "fits": w * k <= pw + 1e-6 and h * k <= ph + 1e-6}


def extents(ed):
    """Tüm çizimin sınır kutusu ya da None."""
    ed.ensure_index()
    boxes = [g.bbox for _, g in ed.index.geo.values()]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def window_for(ed, view, s):
    if s.area == "extents":
        return extents(ed)
    if s.area == "view":
        r = view.mapToScene(view.viewport().rect()).boundingRect()
        return (r.left(), -r.bottom(), r.right(), -r.top()) if view_flipped(view) else (r.left(), r.top(), r.right(), r.bottom())
    return s.window


def view_flipped(view):
    """Görünümde Y ekseni çevrilmişse (sahne y'si = -dxf y'si)."""
    return view.transform().m22() < 0 and False


class PrintScene:
    """Baskı için ayrı sahne: beyaz zemin, siyah-beyaz ya da renk; kalem kalınlıkları kâğıt ölçüsünde yeniden ayarlanabilir."""

    def __init__(self, doc, ents, mono, layout=None):
        from .view import draw_to_scene, replay_to_scene       # döngüsel içe aktarmayı önlemek için geç
        self.scene = QGraphicsScene()
        cfg = Configuration(background_policy=BackgroundPolicy.WHITE,
                            color_policy=ColorPolicy.BLACK if mono else ColorPolicy.COLOR,
                            min_hatch_line_distance=1e-6, hatching_timeout=5.0)
        # örneklemeli çizim (blok kopyaları bir kez hesaplanır) + toplayan oynatıcı; bkz. view.draw_to_scene
        if layout is not None:
            draw_to_scene(self.scene, doc, cfg, layout=layout)
            from .layouts import attach_viewports, psltscale
            players = {}                   # aynı ölçekli pencereler model çizimini paylaşır

            def fill(tmp, k):
                key = round(k, 12)
                if key in players:
                    replay_to_scene(tmp, doc, players[key])
                    return
                with psltscale(doc, k):
                    players[key] = draw_to_scene(tmp, doc, cfg)
            attach_viewports(self.scene, layout, fill)
        elif ents is not None:
            draw_to_scene(self.scene, doc, cfg, entities=ents)
        else:
            draw_to_scene(self.scene, doc, cfg)
        self.items = []
        for it in self.scene.items():
            if hasattr(it, "pen"):
                self.items.append((it, it.pen().widthF()))
        self.pens = None
        self.orig = {id(it): (it.pen().color(), it.brush() if hasattr(it, 'brush') else None) for it, _w in self.items}

    def used_acis(self):
        from .pentable import aci_of
        return sorted({a for it, _w in self.items if (a := aci_of(it.pen().color())) is not None})

    def set_dpi(self, dpi, weights, hairline_mm=0.18):
        """Kalem kalınlığı: 72 dpi'daki piksel genişliği × dpi/72 (kalınlıklar kullanılmazsa tek ince çizgi).
        Kalem tablosu varsa renk ve kalınlık tablodan gelir."""
        from .pentable import aci_of
        for it, w0 in self.items:
            p = it.pen()
            if self.orig is not None:
                c0, b0 = self.orig[id(it)]            # önceki tablo uygulanmış olabilir
                p.setColor(c0)
                if b0 is not None:
                    it.setBrush(b0)
            p.setWidthF(max(w0, 0.1) * dpi / 72 if weights else hairline_mm / 25.4 * dpi)
            if self.pens is not None:
                col, lw = self.pens.get(aci_of(p.color()))
                if col:
                    p.setColor(QColor(col))
                    b = it.brush() if hasattr(it, "brush") else None
                    if b is not None and b.style() == Qt.SolidPattern:
                        it.setBrush(QColor(col))
                if lw:
                    p.setWidthF(lw / 25.4 * dpi)
            p.setCosmetic(True)
            it.setPen(p)


def collect(ed, win, s):
    """Pencere içindeki nesneler (ya da tüm çizim için None)."""
    if s.area == "extents":
        return None
    ed.ensure_index()
    seen, out = set(), []
    for e, _g in ed.index.query(win):
        if id(e) not in seen and e.is_alive and ed._selectable(e):
            seen.add(id(e))
            out.append(e)
    return out


def paint(painter, ps, win, lay, ppm):
    """painter'a (aygıt pikseli, ppm = piksel/mm) çizer. Kâğıt sol-üst köşede, yukarı doğru Y çizim ekseni."""
    k = lay["k"]
    ox, oy = lay["origin"]
    W, H = lay["page"]
    w, h = win[2] - win[0], win[3] - win[1]
    painter.save()
    painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    painter.setClipRect(QRectF(ox * ppm, (H - oy - h * k) * ppm, w * k * ppm, h * k * ppm))
    painter.translate(ox * ppm, (H - oy) * ppm)             # çizimin sol-alt köşesi
    painter.scale(k * ppm, -k * ppm)
    painter.translate(-win[0], -win[1])
    src = QRectF(win[0], win[1], w, h)
    ps.scene.render(painter, src, src, Qt.IgnoreAspectRatio)
    painter.restore()


def preview_image(ps, win, lay, s, longest=760):
    W, H = lay["page"]
    ppm = longest / max(W, H)
    img = QImage(int(W * ppm) + 1, int(H * ppm) + 1, QImage.Format_RGB32)
    img.fill(Qt.white)
    ps.set_dpi(ppm * 25.4, s.weights)
    p = QPainter(img)
    paint(p, ps, win, lay, ppm)
    p.setPen(QColor("#9aa"))
    m = s.margin * ppm
    p.drawRect(QRectF(m, m, (W - 2 * s.margin) * ppm, (H - 2 * s.margin) * ppm))     # kenar boşluğu çerçevesi
    p.end()
    return img


def make_printer(s, pdf_path, lay):
    pr = QPrinter(QPrinter.HighResolution)
    if s.printer is None:
        pr.setOutputFormat(QPrinter.PdfFormat)
        pr.setOutputFileName(pdf_path)
    else:
        pr.setPrinterName(s.printer)
    W, H = lay["page"]
    short, long = min(W, H), max(W, H)
    pr.setPageLayout(QPageLayout(QPageSize(QSizeF(short, long), QPageSize.Millimeter),
                                 QPageLayout.Landscape if W > H else QPageLayout.Portrait,
                                 QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter))
    return pr


def print_to(pr, ps, win, lay, s):
    dpi = pr.resolution()
    ppm = dpi / 25.4
    ps.set_dpi(dpi, s.weights)
    p = QPainter()
    if not p.begin(pr):
        raise RuntimeError("Yazıcı başlatılamadı.")
    try:
        paint(p, ps, win, lay, ppm)
    finally:
        p.end()
