"""Düzen (paper space) yazdırma ayarları: kâğıt, basılan alan ve ölçek."""
INCH_MM = 25.4


def paper_info(lo):
    """Düzenin sayfa kurulumundan {win, k, page, sheet}:
    win: basılan alan (kâğıt uzayı birimi), k: mm / kâğıt uzayı birimi, page: kâğıt (W, H) mm (yönüyle)."""
    d = lo.dxf
    f = INCH_MM if d.get("plot_paper_units", 1) == 0 else 1.0
    pw, ph = d.get("paper_width", 297.0), d.get("paper_height", 210.0)
    if d.get("plot_rotation", 0) in (1, 3):
        pw, ph = ph, pw
    win = None
    if d.get("plot_type", 0) == 4:
        x0, y0, x1, y1 = (d.get(k, 0.0) for k in ("plot_window_x1", "plot_window_y1", "plot_window_x2", "plot_window_y2"))
        if x1 - x0 > 1e-6 and y1 - y0 > 1e-6:
            win = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    if win is None:
        win = (0.0, 0.0, pw / f, ph / f)
    w, h = win[2] - win[0], win[3] - win[1]
    num, den = d.get("scale_numerator", 1.0), d.get("scale_denominator", 1.0)
    if d.get("plot_layout_flags", 0) & 16 and num > 0 and den > 0:     # standart ölçek kullan
        k = f * num / den
    else:                                                               # sığdır
        k = min(pw / w, ph / h)
    return {"win": win, "k": k, "page": (pw, ph), "unit": f}


def print_layout(info):
    """printing.layout ile aynı sözlük biçimi: alan kâğıdın ortasına konur."""
    x0, y0, x1, y1 = info["win"]
    k, (W, H) = info["k"], info["page"]
    w, h = (x1 - x0) * k, (y1 - y0) * k
    return {"page": (W, H), "k": k, "origin": ((W - w) / 2, (H - h) / 2), "n": 1.0 / k if k else 1.0,
            "size_mm": (w, h), "fits": w <= W + 1e-6 and h <= H + 1e-6}


# ---- pencereler (viewport): model görünümünü kâğıda yerleştirir ----
PAPERS = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594), "A0": (1189, 841)}


def viewports(lo):
    """Düzendeki model görünümü pencereleri: [(kâğıt dikdörtgeni (x0,y0,x1,y1), model merkezi, k)]; k = kâğıt birimi / model birimi."""
    out = []
    for e in lo:
        if e.dxftype() != "VIEWPORT" or e.dxf.get("id", 0) == 1 or e.dxf.get("status", 1) == 0:
            continue
        d = e.dxf
        vh, w, h = d.get("view_height", 0.0), d.width, d.height
        if vh <= 0 or w <= 0 or h <= 0:
            continue
        c, vc = d.center, d.get("view_center_point", (0, 0))
        out.append(((c.x - w / 2, c.y - h / 2, c.x + w / 2, c.y + h / 2), (vc[0], vc[1]), h / vh))
    return out


from contextlib import contextmanager


@contextmanager
def psltscale(doc, k):
    """PSLTSCALE=1 (varsayılan): pencerede çizgi tipi desenleri pencere ölçeğinden bağımsız, kâğıt boyutunda görünür.
    Çizim sırasında LTSCALE geçici olarak 1/k ile çarpılır (pencere sahneyi k ile küçültür)."""
    old = doc.header.get("$LTSCALE", 1.0)
    on = doc.header.get("$PSLTSCALE", 1) and k > 0
    if on:
        doc.header["$LTSCALE"] = old / k
    try:
        yield
    finally:
        if on:
            doc.header["$LTSCALE"] = old


def attach_viewports(scene, lo, fill_model):
    """Her pencere için model çizimini kırpılmış bir öğe grubu olarak sahneye koyar.
    fill_model(tmp_scene, k): modeli verilen sahneye çizer (k: pencere ölçeği, PSLTSCALE için) (görünüm: kayıtlı çizim, baskı: ezdxf)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QPen, QTransform
    from PySide6.QtWidgets import QGraphicsItemGroup, QGraphicsRectItem, QGraphicsScene
    for rect, vc, k in viewports(lo):
        tmp = QGraphicsScene()
        fill_model(tmp, k)
        r = QRectF(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
        clip = QGraphicsRectItem(r)
        clip.setPen(QPen(Qt.NoPen))
        clip.setFlag(QGraphicsRectItem.ItemClipsChildrenToShape, True)
        grp = QGraphicsItemGroup(clip)
        for it in [i for i in tmp.items() if i.parentItem() is None]:
            tmp.removeItem(it)
            grp.addToGroup(it)
        grp.setTransform(QTransform().translate(r.center().x(), r.center().y()).scale(k, k).translate(-vc[0], -vc[1]))
        scene.addItem(clip)
        clip.setZValue(1)
        frame = QGraphicsRectItem(r)
        frame.setPen(QPen(Qt.gray, 0))
        scene.addItem(frame)
        frame.setZValue(2)


def new_layout(doc, name, paper, landscape, model_box, vp_scale=None, margin=10.0):
    """Yeni düzen: kâğıt boyutu + tüm modeli gösteren bir pencere. vp_scale: 1 kâğıt mm = N model birimi (None: sığdır)."""
    w, h = PAPERS[paper] if isinstance(paper, str) else paper
    if (w < h) == bool(landscape):
        w, h = h, w
    lo = doc.layouts.new(name)
    lo.page_setup(size=(w, h), margins=(0, 0, 0, 0), units="mm")
    add_default_viewport(lo, (w, h), model_box, vp_scale, margin)
    return lo


def add_default_viewport(lo, size, model_box, vp_scale=None, margin=10.0):
    w, h = size
    vw, vh = w - 2 * margin, h - 2 * margin
    if model_box:
        x0, y0, x1, y1 = model_box
        mw, mh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    else:
        mw = mh = 1.0
        cx = cy = 0.0
    if vp_scale:
        view_h = vh * vp_scale
    else:
        view_h = max(mh, mw * vh / vw) * 1.05          # sığdır, kenarda %5 boşluk
    lo.add_viewport(center=(w / 2, h / 2), size=(vw, vh), view_center_point=(cx, cy), view_height=view_h)


# ---- düzen anlık görüntüsü (geri al için) ----
_SNAP_KEYS = ("paper_width", "paper_height", "plot_paper_units", "plot_rotation", "plot_type", "plot_window_x1", "plot_window_y1",
              "plot_window_x2", "plot_window_y2", "scale_numerator", "scale_denominator", "plot_layout_flags", "plot_origin_x_offset",
              "plot_origin_y_offset", "paper_size", "standard_scale_type")


def snapshot(lo):
    """Düzenin sayfa ayarları ve nesneleri (kopya)."""
    attrs = {}
    for k in _SNAP_KEYS:
        try:
            if lo.dxf.hasattr(k):
                attrs[k] = lo.dxf.get(k)
        except Exception:
            pass
    return {"attrs": attrs, "ents": [e.copy() for e in lo]}


def restore_into(lo, snap):
    for e in list(lo):
        lo.delete_entity(e)
    for k, v in snap["attrs"].items():
        try:
            lo.dxf.set(k, v)
        except Exception:
            pass
    for e in snap["ents"]:
        lo.add_entity(e.copy())


def restore_layout(doc, name, snap):
    lo = doc.layouts.new(name)
    restore_into(lo, snap)
    return lo
