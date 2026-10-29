"""Yakalama işaretleri: her tür için AutoCAD benzeri şekil (uç: kare, orta: üçgen, merkez: daire…)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

KINDS = ("uç", "orta", "merkez", "çeyrek", "kesişim", "ekleme", "dik", "teğet", "nokta", "yakın", "uzantı", "paralel")
NAMES = {"uç": "Uç noktası", "orta": "Orta nokta", "merkez": "Merkez", "çeyrek": "Çeyrek nokta", "kesişim": "Kesişim",
         "ekleme": "Ekleme noktası", "dik": "Dik (perpendicular)", "teğet": "Teğet", "nokta": "Nokta (node)", "yakın": "En yakın", "uzantı": "Uzantı", "paralel": "Paralel"}
TOKENS = {"uç": "END", "orta": "MID", "merkez": "CEN", "çeyrek": "QUA", "kesişim": "INT", "ekleme": "INS", "dik": "PER", "teğet": "TAN",
          "nokta": "NOD", "yakın": "NEA", "uzantı": "EXT", "paralel": "PAR"}


def draw_marker(p, kind, cx, cy, r):
    p.save()
    p.setBrush(Qt.NoBrush)
    P = lambda x, y: QPointF(cx + x * r, cy + y * r)
    if kind == "uç":
        p.drawRect(QRectF(cx - r, cy - r, 2 * r, 2 * r))
    elif kind == "orta":
        p.drawPolygon(QPolygonF([P(0, -1), P(1, 0.8), P(-1, 0.8)]))
    elif kind == "merkez":
        p.drawEllipse(QPointF(cx, cy), r, r)
    elif kind == "çeyrek":
        p.drawPolygon(QPolygonF([P(0, -1), P(1, 0), P(0, 1), P(-1, 0)]))
    elif kind == "kesişim":
        p.drawLine(P(-1, -1), P(1, 1)); p.drawLine(P(-1, 1), P(1, -1))
    elif kind == "ekleme":
        p.drawRect(QRectF(cx - r, cy - r * 0.3, r * 1.3, r * 1.3)); p.drawRect(QRectF(cx - r * 0.3, cy - r, r * 1.3, r * 1.3))
    elif kind == "dik":
        p.drawPolyline(QPolygonF([P(-1, -1), P(-1, 1), P(1, 1)])); p.drawPolyline(QPolygonF([P(-1, 0.1), P(-0.1, 0.1), P(-0.1, 1)]))
    elif kind == "teğet":
        p.drawEllipse(QPointF(cx, cy), r * 0.8, r * 0.8); p.drawLine(P(-1, -1), P(1, -1))
    elif kind == "nokta":
        p.drawEllipse(QPointF(cx, cy), r, r); p.drawLine(P(-0.7, -0.7), P(0.7, 0.7)); p.drawLine(P(-0.7, 0.7), P(0.7, -0.7))
    elif kind == "yakın":
        p.drawPolygon(QPolygonF([P(-1, -1), P(1, -1), P(-1, 1), P(1, 1)]))
    elif kind == "uzantı":
        p.drawLine(P(-1, 0), P(-0.3, 0)); p.drawLine(P(0.1, 0), P(0.4, 0)); p.drawLine(P(0.8, 0), P(1, 0))
        p.drawLine(P(0.8, -0.3), P(0.8, 0.3))
    elif kind == "paralel":
        p.drawLine(P(-1, 0.3), P(0.4, -1)); p.drawLine(P(-0.4, 1), P(1, -0.3))
    else:
        p.drawRect(QRectF(cx - r, cy - r, 2 * r, 2 * r))
    p.restore()


_icons = {}


def icon(kind, color="#2e7d32"):
    if (kind, color) not in _icons:
        pm = QPixmap(20, 20)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(color), 1.6))
        draw_marker(p, kind, 10, 10, 6)
        p.end()
        _icons[(kind, color)] = QIcon(pm)
    return _icons[(kind, color)]
