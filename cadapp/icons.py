"""Araç çubuğu simgeleri: kodla çizilen vektör simgeler (AutoCAD benzeri düğmeler). Koordinat ızgarası 24×24."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

ACCENT = QColor("#2f80ed")
SIZES = (24, 32, 48, 64)


def _pt(x, y):
    return QPointF(x, y)


def _arrow(p, a, b, size=3.0):
    """a→b çizgisi ve b ucunda ok başı."""
    p.drawLine(_pt(*a), _pt(*b))
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    pts = [_pt(*b), _pt(b[0] - size * math.cos(ang - 0.45), b[1] - size * math.sin(ang - 0.45)),
           _pt(b[0] - size * math.cos(ang + 0.45), b[1] - size * math.sin(ang + 0.45))]
    p.save(); p.setBrush(p.pen().color()); p.drawPolygon(QPolygonF(pts)); p.restore()


def _dot(p, x, y, r=1.6):
    p.save(); p.setBrush(ACCENT); p.setPen(Qt.NoPen); p.drawEllipse(_pt(x, y), r, r); p.restore()


def _acc(p, w=None):
    pen = QPen(p.pen()); pen.setColor(ACCENT)
    if w:
        pen.setWidthF(w)
    p.setPen(pen)


def _dash(p):
    pen = QPen(p.pen()); pen.setStyle(Qt.DashLine); pen.setDashPattern([2, 1.6]); p.setPen(pen)


def _plain(p):
    pen = QPen(p.pen()); pen.setStyle(Qt.SolidLine); p.setPen(pen)


def _text(p, s, x, y, size=13, bold=True):
    f = QFont("sans-serif"); f.setPixelSize(size); f.setBold(bold); p.setFont(f)
    p.save(); p.setBrush(Qt.NoBrush)
    p.drawText(QRectF(x, y, 24 - x * 2 if x < 12 else 24 - x, size + 6), Qt.AlignLeft | Qt.AlignTop, s)
    p.restore()


def _draw_line(p):
    _acc(p); p.drawLine(_pt(4, 19), _pt(20, 5)); _dot(p, 4, 19); _dot(p, 20, 5)


def _draw_pline(p):
    _acc(p); p.drawPolyline(QPolygonF([_pt(3, 18), _pt(9, 7), _pt(14, 15), _pt(21, 5)]))
    for x, y in ((3, 18), (9, 7), (14, 15), (21, 5)): _dot(p, x, y, 1.4)


def _draw_rect(p):
    _acc(p); p.drawRect(QRectF(4, 6, 16, 12)); _dot(p, 4, 6, 1.4); _dot(p, 20, 18, 1.4)


def _draw_circle(p):
    _acc(p); p.drawEllipse(_pt(12, 12), 8, 8); _dot(p, 12, 12, 1.2)


def _draw_arc(p):
    _acc(p); path = QPainterPath(); path.arcMoveTo(QRectF(3, 7, 18, 18), 20); path.arcTo(QRectF(3, 7, 18, 18), 20, 140); p.drawPath(path)
    _dot(p, 12 + 9 * math.cos(math.radians(20)), 16 - 9 * math.sin(math.radians(20)), 1.4)
    _dot(p, 12 + 9 * math.cos(math.radians(160)), 16 - 9 * math.sin(math.radians(160)), 1.4)


def _pan(p):
    for a, b in (((12, 12), (12, 3)), ((12, 12), (12, 21)), ((12, 12), (3, 12)), ((12, 12), (21, 12))):
        _arrow(p, a, b, 3.2)


def _fit(p):
    for (x, y, dx, dy) in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
        p.drawPolyline(QPolygonF([_pt(x + 6 * dx, y), _pt(x, y), _pt(x, y + 6 * dy)]))
    _acc(p); p.drawRect(QRectF(8, 8, 8, 8))


def _print(p):
    p.drawRect(QRectF(3, 9, 18, 8)); p.drawRect(QRectF(7, 3, 10, 6)); p.drawRect(QRectF(7, 14, 10, 7))
    _acc(p); p.drawLine(_pt(9, 17), _pt(15, 17)); p.drawLine(_pt(9, 19), _pt(15, 19))


def _move(p):
    _dash(p); p.drawRect(QRectF(11, 11, 10, 8)); _plain(p); p.drawRect(QRectF(3, 5, 10, 8)); _acc(p); _arrow(p, (9, 11), (19, 17), 3.5)


def _copy(p):
    p.drawRect(QRectF(3, 3, 12, 12)); _acc(p); p.drawRect(QRectF(9, 9, 12, 12))


def _rotate(p):
    path = QPainterPath(); path.arcMoveTo(QRectF(4, 4, 16, 16), 40); path.arcTo(QRectF(4, 4, 16, 16), 40, 270); p.drawPath(path)
    _acc(p); _arrow(p, (14.5, 3.5), (19.5, 6.5), 4)
    p.setBrush(ACCENT); p.drawEllipse(_pt(12, 12), 1.3, 1.3)


def _scale(p):
    p.drawRect(QRectF(3, 11, 10, 10)); _acc(p); p.drawRect(QRectF(8, 3, 13, 13) if False else QRectF(12, 3, 9, 9)); _arrow(p, (9, 15), (17, 7), 3)


def _mirror(p):
    _dash(p); p.drawLine(_pt(12, 2), _pt(12, 22)); _plain(p)
    p.drawPolygon(QPolygonF([_pt(3, 18), _pt(10, 18), _pt(10, 6)]))
    _acc(p); p.drawPolygon(QPolygonF([_pt(21, 18), _pt(14, 18), _pt(14, 6)]))


def _offset(p):
    p.drawArc(QRectF(2, 8, 18, 18), 60 * 16, 60 * 16) if False else None
    p.drawLine(_pt(3, 8), _pt(21, 8)); _acc(p); p.drawLine(_pt(3, 16), _pt(21, 16)); _arrow(p, (12, 9.5), (12, 14.5), 3)


def _trim(p):
    p.drawLine(_pt(12, 3), _pt(12, 21)); _plain(p); p.drawLine(_pt(3, 12), _pt(12, 12)); _acc(p); _dash(p); p.drawLine(_pt(12, 12), _pt(21, 12))
    _plain(p); p.setPen(QPen(QColor("#d9534f"), 1.6)); p.drawLine(_pt(15, 8), _pt(19, 16)) if False else None


def _extend(p):
    p.drawLine(_pt(20, 3), _pt(20, 21)); _acc(p); p.drawLine(_pt(3, 12), _pt(15, 12)); _dash(p); p.drawLine(_pt(15, 12), _pt(20, 12))
    _plain(p); _arrow(p, (11, 12), (18, 12), 3.2)


def _explode(p):
    p.drawRect(QRectF(3, 3, 7, 7)); p.drawRect(QRectF(14, 3, 7, 7)); p.drawRect(QRectF(3, 14, 7, 7)); _acc(p); p.drawRect(QRectF(14, 14, 7, 7))
    _arrow(p, (12, 12), (12.5, 12.5), 1) if False else None


def _stretch(p):
    _dash(p); p.drawRect(QRectF(11, 3, 10, 18)); _plain(p); p.drawRect(QRectF(3, 7, 14, 10)); _acc(p); _arrow(p, (14, 12), (22, 12), 3.2)


def _dimline(p, a, b, off):
    """a–b arası, normal doğrultusunda off kadar öteden ölçü çizgisi."""
    ang = math.atan2(b[1] - a[1], b[0] - a[0]); nx, ny = -math.sin(ang) * off, math.cos(ang) * off
    a2, b2 = (a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny)
    p.drawLine(_pt(*a), _pt(a2[0] + nx * .2, a2[1] + ny * .2)); p.drawLine(_pt(*b), _pt(b2[0] + nx * .2, b2[1] + ny * .2))
    _acc(p); _arrow(p, ((a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2), a2, 3); _arrow(p, ((a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2), b2, 3)


def _dim(p):
    p.drawLine(_pt(4, 20), _pt(4, 8)); p.drawLine(_pt(20, 20), _pt(20, 8)); _acc(p)
    _arrow(p, (12, 11), (4, 11), 3); _arrow(p, (12, 11), (20, 11), 3)


def _dimaligned(p):
    _dimline(p, (4, 20), (18, 20 - 14 * 0.6), -5)


def _dimradius(p):
    p.drawEllipse(_pt(11, 13), 8, 8); _acc(p); _arrow(p, (11, 13), (17, 7.3), 3.5); _dot(p, 11, 13, 1.2)


def _dimdiameter(p):
    p.drawEllipse(_pt(12, 12), 8, 8); _acc(p); _arrow(p, (12, 12), (17.7, 6.3), 3.5); _arrow(p, (12, 12), (6.3, 17.7), 3.5)


def _dimangular(p):
    p.drawLine(_pt(3, 20), _pt(21, 20)); p.drawLine(_pt(3, 20), _pt(15, 4)); _acc(p)
    path = QPainterPath(); path.arcMoveTo(QRectF(-5, 12, 16, 16), 0); path.arcTo(QRectF(-5, 12, 16, 16), 0, 55); p.drawPath(path)
    path = QPainterPath(); path.arcMoveTo(QRectF(-8, 9, 22, 22), 0); path.arcTo(QRectF(-8, 9, 22, 22), 0, 53); p.drawPath(path)


def _dimbaseline(p):
    p.drawLine(_pt(4, 21), _pt(4, 4)); p.drawLine(_pt(12, 21), _pt(12, 12)); p.drawLine(_pt(20, 21), _pt(20, 4)); _acc(p)
    p.drawLine(_pt(4, 10), _pt(12, 10)) if False else None
    _arrow(p, (8, 15), (4, 15), 2.6); _arrow(p, (8, 15), (12, 15), 2.6)
    _arrow(p, (12, 7), (4, 7), 2.6); _arrow(p, (12, 7), (20, 7), 2.6)


def _dimsettings(p):
    _dim(p)
    p.setPen(QPen(QColor("#888"), 1.4)); p.setBrush(QColor("#888"))
    p.drawEllipse(_pt(18.5, 18.5), 3.4, 3.4)
    for i in range(6):
        a = math.radians(60 * i); p.drawLine(_pt(18.5 + 3.4 * math.cos(a), 18.5 + 3.4 * math.sin(a)), _pt(18.5 + 5.2 * math.cos(a), 18.5 + 5.2 * math.sin(a)))


def _block(p):
    p.drawRect(QRectF(4, 6, 16, 14)); _acc(p); p.drawLine(_pt(4, 11), _pt(20, 11)); p.drawLine(_pt(9, 6), _pt(9, 3)); p.drawLine(_pt(15, 6), _pt(15, 3)); p.drawLine(_pt(9, 3), _pt(15, 3))


def _insert(p):
    p.drawRect(QRectF(4, 12, 16, 9)); _acc(p); _arrow(p, (12, 2), (12, 11), 3.5)


def _undo(p):
    path = QPainterPath(); path.moveTo(7, 9); path.cubicTo(18, 4, 21, 14, 18, 19); p.setBrush(Qt.NoBrush); p.drawPath(path); _acc(p); _arrow(p, (11, 5), (6, 9.5), 4)


def _redo(p):
    path = QPainterPath(); path.moveTo(17, 9); path.cubicTo(6, 4, 3, 14, 6, 19); p.setBrush(Qt.NoBrush); p.drawPath(path); _acc(p); _arrow(p, (13, 5), (18, 9.5), 4)


def _erase(p):
    p.save(); p.translate(12, 12); p.rotate(-35)
    p.drawRect(QRectF(-8, -4, 16, 8)); _acc(p); p.drawLine(_pt(-1, -4), _pt(-1, 4)); p.restore()
    p.drawLine(_pt(3, 21), _pt(21, 21))


def _txt(p):
    _text(p, "A", 5, 1, 19)
    _acc(p); p.drawLine(_pt(3, 22), _pt(21, 22))


def _mtxt(p):
    _text(p, "A", 3, 0, 14)
    _acc(p); p.drawLine(_pt(13, 8), _pt(21, 8)); p.drawLine(_pt(13, 13), _pt(21, 13)); p.drawLine(_pt(3, 18), _pt(21, 18)); p.drawLine(_pt(3, 22), _pt(15, 22))


def _attdef(p):
    _text(p, "A", 3, 1, 17); _acc(p); p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(13, 12, 9, 9)); p.drawLine(_pt(15, 15), _pt(20, 15)); p.drawLine(_pt(15, 18), _pt(18, 18))


def _tstyle(p):
    _text(p, "A", 2, 2, 17); _acc(p); _text(p, "a", 13, 7, 14); p.setPen(QPen(ACCENT, 1.6))


def _ltypes(p):
    p.drawLine(_pt(3, 6), _pt(21, 6)); _dash(p); p.drawLine(_pt(3, 12), _pt(21, 12)); _acc(p)
    pen = QPen(p.pen()); pen.setDashPattern([4, 1.5, 0.8, 1.5]); p.setPen(pen); p.drawLine(_pt(3, 18), _pt(21, 18))


def _fillet(p):
    p.drawLine(_pt(4, 3), _pt(4, 15)); p.drawLine(_pt(9, 20), _pt(21, 20))
    path = QPainterPath(); path.moveTo(4, 15); path.quadTo(4, 20, 9, 20); _acc(p); p.drawPath(path)


def _chamfer(p):
    p.drawLine(_pt(4, 3), _pt(4, 14)); p.drawLine(_pt(10, 20), _pt(21, 20)); _acc(p); p.drawLine(_pt(4, 14), _pt(10, 20))


def _array(p):
    for x in (4, 14):
        for y in (4, 14):
            p.drawRect(QRectF(x, y, 6, 6)) if (x, y) == (4, 4) else (_acc(p), p.drawRect(QRectF(x, y, 6, 6)))
            _plain(p)


def _break(p):
    p.drawLine(_pt(3, 12), _pt(9, 12)); p.drawLine(_pt(15, 12), _pt(21, 12)); _acc(p)
    p.drawLine(_pt(9, 7), _pt(11, 17)); p.drawLine(_pt(13, 7), _pt(15, 17))


def _join(p):
    p.drawLine(_pt(3, 17), _pt(12, 17)); _acc(p); p.drawLine(_pt(12, 17), _pt(21, 7)); _dot(p, 12, 17)


def _matchprop(p):
    p.drawRect(QRectF(3, 3, 8, 8)); _acc(p); p.drawRect(QRectF(13, 13, 8, 8)); _arrow(p, (9, 9), (15, 15), 3.5)


def _polygon(p):
    _acc(p); p.drawPolygon(QPolygonF([_pt(12 + 9 * math.cos(math.radians(90 + 60 * k)), 12 - 9 * math.sin(math.radians(90 + 60 * k))) for k in range(6)]))


def _ellipse(p):
    _acc(p); p.drawEllipse(_pt(12, 12), 9, 5.5); _dot(p, 12, 12, 1.2)


def _point(p):
    _dot(p, 12, 12, 2.5); p.drawLine(_pt(12, 3), _pt(12, 7)); p.drawLine(_pt(12, 17), _pt(12, 21)); p.drawLine(_pt(3, 12), _pt(7, 12)); p.drawLine(_pt(17, 12), _pt(21, 12))


def _hatch(p):
    p.drawRect(QRectF(4, 4, 16, 16)); _acc(p, 1.2)
    for c in (-12, -6, 0, 6, 12):                 # y = x + c çizgileri, kare içine kırpılmış
        x0, x1 = max(4, 4 - c), min(20, 20 - c)
        if x1 > x0:
            p.drawLine(_pt(x0, x0 + c), _pt(x1, x1 + c))


def _spline(p):
    path = QPainterPath(_pt(3, 17)); path.cubicTo(_pt(8, 3), _pt(11, 3), _pt(13, 12)); path.cubicTo(_pt(15, 21), _pt(18, 21), _pt(21, 7))
    _acc(p); p.drawPath(path)
    for x, y in ((3, 17), (13, 12), (21, 7)):
        _dot(p, x, y)


def _leader(p):
    _arrow(p, (14, 15), (4, 5), 4.0)
    p.drawLine(_pt(14, 15), _pt(19, 15)); _acc(p, 1.4)
    p.drawLine(_pt(15, 19), _pt(21, 19))


def _xline(p):
    _dash(p); p.drawLine(_pt(2, 20), _pt(22, 4)); _plain(p)
    _acc(p, 1.4); _dot(p, 12, 12)


def _page(p):
    path = QPainterPath(); path.moveTo(5, 3); path.lineTo(14, 3); path.lineTo(19, 8); path.lineTo(19, 21); path.lineTo(5, 21); path.closeSubpath()
    p.drawPath(path); p.drawPolyline(QPolygonF([_pt(14, 3), _pt(14, 8), _pt(19, 8)]))


def _new(p):
    _page(p); _acc(p, 1.6); p.drawLine(_pt(12, 12), _pt(12, 18)); p.drawLine(_pt(9, 15), _pt(15, 15))


def _open(p):
    path = QPainterPath(); path.moveTo(3, 19); path.lineTo(3, 6); path.lineTo(9, 6); path.lineTo(11, 8); path.lineTo(18, 8); path.lineTo(18, 11)
    p.drawPath(path)
    _acc(p); p.drawPolyline(QPolygonF([_pt(3, 19), _pt(6, 11), _pt(22, 11), _pt(19, 19), _pt(3, 19)]))


def _save(p):
    path = QPainterPath(); path.moveTo(4, 4); path.lineTo(17, 4); path.lineTo(20, 7); path.lineTo(20, 20); path.lineTo(4, 20); path.closeSubpath()
    p.drawPath(path); p.drawRect(QRectF(8, 4, 7, 5)); _acc(p); p.drawRect(QRectF(7, 13, 10, 7))


def _saveas(p):
    path = QPainterPath(); path.moveTo(3, 4); path.lineTo(15, 4); path.lineTo(18, 7); path.lineTo(18, 12); p.drawPath(path)
    p.drawPolyline(QPolygonF([_pt(3, 4), _pt(3, 20), _pt(11, 20)])); p.drawRect(QRectF(6, 4, 6, 4))
    _acc(p, 1.6); p.drawLine(_pt(13, 20), _pt(21, 12)); p.drawLine(_pt(13, 20), _pt(13, 17)); p.drawLine(_pt(13, 20), _pt(16, 20))


def _feedback(p):
    """Konuşma balonu ve ünlem."""
    _acc(p)
    path = QPainterPath()
    path.addRoundedRect(QRectF(3, 4, 18, 12), 3, 3)
    p.drawPath(path)
    p.drawPolyline(QPolygonF([_pt(8, 16), _pt(7, 21), _pt(12, 16)]))
    p.drawLine(_pt(12, 7), _pt(12, 11))
    _dot(p, 12, 13.6, 1.0)


DRAWERS = {"feedback": _feedback, "new": _new, "open": _open, "save": _save, "saveas": _saveas, "xline": _xline, "ray": _xline, "spline": _spline, "leader": _leader, "polygon": _polygon, "ellipse": _ellipse, "point": _point, "hatch": _hatch,
           "fillet": _fillet, "chamfer": _chamfer, "array": _array, "break": _break, "join": _join, "matchprop": _matchprop,
           "pan": _pan, "fit": _fit, "print": _print, "line": _draw_line, "pline": _draw_pline, "rect": _draw_rect,
           "circle": _draw_circle, "arc": _draw_arc, "move": _move, "copy": _copy, "rotate": _rotate, "scale": _scale,
           "mirror": _mirror, "offset": _offset, "trim": _trim, "extend": _extend, "explode": _explode, "stretch": _stretch,
           "dim": _dim, "dimaligned": _dimaligned, "dimradius": _dimradius, "dimdiameter": _dimdiameter,
           "dimangular": _dimangular, "dimbaseline": _dimbaseline, "dimsettings": _dimsettings, "block": _block,
           "insert": _insert, "undo": _undo, "redo": _redo, "erase": _erase, "text": _txt, "mtext": _mtxt,
           "attdef": _attdef, "textstyle": _tstyle, "linetypes": _ltypes}
_cache = {}


def icon(name, ink=None):
    """name simgesi; ink: ana çizgi rengi (varsayılan: uygulamanın yazı rengi). Karanlık/aydınlık temada okunur."""
    if ink is None:
        ink = QApplication.palette().windowText().color()
    key = (name, ink.rgb())
    if key in _cache:
        return _cache[key]
    ic = QIcon()
    for s in SIZES:
        pm = QPixmap(s, s); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.scale(s / 24, s / 24)
        pen = QPen(ink, 1.5); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen); p.setBrush(Qt.NoBrush)
        DRAWERS[name](p)
        p.end()
        ic.addPixmap(pm)
    _cache[key] = ic
    return ic
