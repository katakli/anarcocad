"""Çizimi SVG ya da PNG olarak dışa aktarır (model uzayı, tüm çizim ya da verilen pencere; beyaz zemin, renkli)."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QImage, QPainter


def _window(ed, ps, window):
    """Dışa aktarılacak dikdörtgen. Verilmediyse tüm çizim: dizin sınırları + gerçekten çizilenin (yazı taşmaları dahil) sınırları;
    sonsuz doğrular gibi çok uzaklara uzananlar dizin sınırının dörtte biri kadar payla kırpılır."""
    from .printing import extents
    ext = window or extents(ed)
    if window is None:
        r = ps.scene.itemsBoundingRect()
        sr = (r.left(), r.top(), r.right(), r.bottom()) if not r.isEmpty() else None
        if ext and sr:
            m = max(ext[2] - ext[0], ext[3] - ext[1]) * 0.25
            sr = (max(sr[0], ext[0] - m), max(sr[1], ext[1] - m), min(sr[2], ext[2] + m), min(sr[3], ext[3] + m))
            ext = (min(ext[0], sr[0]), min(ext[1], sr[1]), max(ext[2], sr[2]), max(ext[3], sr[3]))
        elif sr and not ext:
            ext = sr
    win = ext
    if not win or win[2] - win[0] <= 0 or win[3] - win[1] <= 0:
        return None
    pad = max(win[2] - win[0], win[3] - win[1]) * 0.01
    return (win[0] - pad, win[1] - pad, win[2] + pad, win[3] + pad)


def export_image(ed, path, longest=2400, window=None, mono=False):
    """path uzantısı .svg ya da .png. longest: uzun kenar (piksel). Dönüş: yazılan (genişlik, yükseklik) ya da None (boş çizim)."""
    from .printing import PrintScene
    ps = PrintScene(ed.cad.doc, None, mono)
    win = _window(ed, ps, window)
    if win is None:
        return None
    w, h = win[2] - win[0], win[3] - win[1]
    k = longest / max(w, h)
    W, H = max(int(round(w * k)), 1), max(int(round(h * k)), 1)
    ps.set_dpi(96, True)
    ext = path.lower().rsplit(".", 1)[-1]
    src = QRectF(win[0], win[1], w, h)
    if ext == "png":
        img = QImage(W, H, QImage.Format_ARGB32)
        img.fill(Qt.white)
        p = QPainter(img)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.translate(0, H); p.scale(k, -k); p.translate(-win[0], -win[1])
        ps.scene.render(p, src, src, Qt.IgnoreAspectRatio)
        p.end()
        if not img.save(path, "PNG"):
            raise OSError(f"PNG yazılamadı: {path}")
    elif ext == "svg":
        from PySide6.QtSvg import QSvgGenerator
        g = QSvgGenerator()
        g.setFileName(path)
        g.setSize(QSize(W, H))
        g.setViewBox(QRectF(0, 0, W, H))
        g.setTitle("AnarcoCAD")
        p = QPainter(g)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.fillRect(QRectF(0, 0, W, H), Qt.white)
        p.translate(0, H); p.scale(k, -k); p.translate(-win[0], -win[1])
        ps.scene.render(p, src, src, Qt.IgnoreAspectRatio)
        p.end()
    else:
        raise ValueError("Yalnız .svg ya da .png")
    return W, H
