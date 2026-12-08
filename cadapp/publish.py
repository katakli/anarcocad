"""Toplu çıktı (PUBLISH): seçilen düzenler (ve istenirse model) tek, çok sayfalı PDF'e basılır.
Düzenler kendi sayfa kurulumuyla (kâğıt, ölçek, alan), model ise verilen ayarlarla (varsayılan A3, sığdır) basılır."""
from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrinter

from . import printing as P


def _page_layout(lay):
    W, H = lay["page"]
    short, long_ = min(W, H), max(W, H)
    return QPageLayout(QPageSize(QSizeF(short, long_), QPageSize.Millimeter), QPageLayout.Landscape if W > H else QPageLayout.Portrait,
                       QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)


def pages(ed, names, include_model=False, mono=True, model_settings=None):
    """[(etiket, PrintScene, pencere, yerleşim)]; düzen adları sırasıyla."""
    from . import layouts
    doc = ed.cad.doc
    out = []
    if include_model:
        s = model_settings or P.PrintSettings(ed.dim.unit)
        s.area = "extents"
        win = P.extents(ed)
        if win:
            out.append(("Model", P.PrintScene(doc, None, mono), win, P.layout(win, s)))
    for n in names:
        lo = doc.layouts.get(n)
        info = layouts.paper_info(lo)
        out.append((n, P.PrintScene(doc, None, mono, layout=lo), info["win"], layouts.print_layout(info)))
    return out


def publish_pdf(ed, path, names, include_model=False, mono=True, weights=True, pens=None, model_settings=None):
    """Çok sayfalı PDF yazar; sayfa sayısını döndürür."""
    pg = pages(ed, names, include_model, mono, model_settings)
    if not pg:
        return 0
    pr = QPrinter(QPrinter.HighResolution)
    pr.setOutputFormat(QPrinter.PdfFormat)
    pr.setOutputFileName(str(path))
    pr.setPageLayout(_page_layout(pg[0][3]))
    painter = QPainter()
    if not painter.begin(pr):
        raise RuntimeError("PDF başlatılamadı.")
    try:
        dpi = pr.resolution()
        for i, (_label, ps, win, lay) in enumerate(pg):
            if i:
                pr.setPageLayout(_page_layout(lay))
                pr.newPage()
            ps.pens = pens
            ps.set_dpi(dpi, weights)
            P.paint(painter, ps, win, lay, dpi / 25.4)
    finally:
        painter.end()
    return len(pg)


def publish_dialog(parent, ed):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QLabel, QListWidget, QListWidgetItem,
                                   QMessageBox, QVBoxLayout)
    doc = ed.cad.doc
    names = [lo.name for lo in sorted(doc.layouts, key=lambda l: l.dxf.get("taborder", 0)) if lo.name != "Model"]
    dlg = QDialog(parent)
    dlg.setWindowTitle("Toplu PDF (PUBLISH)")
    dlg.resize(420, 460)
    lay = QVBoxLayout(dlg)
    lay.addWidget(QLabel("Basılacak sayfalar (düzenler kendi sayfa kurulumuyla):"))
    lst = QListWidget()
    model = QListWidgetItem("Model (tüm çizim, A3, sığdır)")
    model.setFlags(model.flags() | Qt.ItemIsUserCheckable); model.setCheckState(Qt.Unchecked if names else Qt.Checked)
    lst.addItem(model)
    for n in names:
        it = QListWidgetItem(n)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked)
        lst.addItem(it)
    lay.addWidget(lst)
    mono = QCheckBox("Siyah-beyaz"); mono.setChecked(True)
    lay.addWidget(mono)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); lay.addWidget(bb)
    if not dlg.exec():
        return
    chosen = [lst.item(i).text() for i in range(1, lst.count()) if lst.item(i).checkState() == Qt.Checked]
    inc_model = model.checkState() == Qt.Checked
    if not chosen and not inc_model:
        return
    base = str(ed.cad.path.with_suffix("")) + "_pafta.pdf" if ed.cad.path else "paftalar.pdf"
    path, _ = QFileDialog.getSaveFileName(parent, "PDF olarak kaydet", base, "PDF (*.pdf)")
    if not path:
        return
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        n = publish_pdf(ed, path, chosen, inc_model, mono.isChecked(), pens=getattr(parent, "print_cfg", None) and parent.print_cfg.pens)
    except Exception as ex:
        QApplication.restoreOverrideCursor()
        QMessageBox.critical(parent, "PUBLISH", str(ex))
        return
    QApplication.restoreOverrideCursor()
    ed.message.emit(f"{n} sayfa yazıldı: {path}")
