"""PDFIMPORT: elle yazılmış PDF (sıkıştırmasız + Flate + form XObject), Qt PDF gidiş-dönüş, ölçek, komut, geri al."""
import os, sys, math, zlib
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import pdfimport as P
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
tmp = tempfile.mkdtemp()

def mkpdf(path, content, form=None, flate=True):
    objs = []
    body = zlib.compress(content) if flate else content
    filt = b"/Filter /FlateDecode " if flate else b""
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 /MediaBox [0 0 200 100] >>")
    res = b"/Resources << /XObject << /Fm1 5 0 R >> >>" if form else b""
    objs.append(b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R " + res + b" >>")
    objs.append(b"<< /Length %d %s>>\nstream\n" % (len(body), filt) + body + b"\nendstream")
    if form:
        objs.append(b"<< /Type /XObject /Subtype /Form /BBox [0 0 100 100] /Matrix [2 0 0 2 0 0] /Length %d >>\nstream\n" % len(form) + form + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out)); out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    open(path, "wb").write(bytes(out))

p1 = os.path.join(tmp, "a.pdf")
mkpdf(p1, b"q 1 0 0 RG 0.5 w 10 10 m 110 10 l S Q\n20 20 30 40 re S\nBT /F1 12 Tf (yazi) Tj ET\n0 0 1 rg 150 50 m 160 50 l 160 60 l h f\n50 50 m 50 77.6 72.4 100 100 100 c S", flate=False)
paths, size, n = P.read_pdf(p1, include_fills=False)
ok(size == (200, 100) and n == 1, "sayfa boyu ve sayısı")
ok(len(paths) == 3, f"3 çizgi yolu (dolgu ve yazı atlandı): {len(paths)}")
ok(paths[0]["pts"] == [(10, 10), (110, 10)] and paths[0]["rgb"] == (1, 0, 0), "kırmızı çizgi")
ok(paths[1]["closed"] and len(paths[1]["pts"]) == 4, "dikdörtgen kapalı")
ok(math.dist(paths[2]["pts"][-1], (100, 100)) < 1e-9 and len(paths[2]["pts"]) > 4, "bezier bölündü")
paths2, _, _ = P.read_pdf(p1, include_fills=True)
ok(len(paths2) == 4 and sum(p["fill"] for p in paths2) == 1, "dolgu istenirse alınır")
p2 = os.path.join(tmp, "b.pdf")
mkpdf(p2, b"1 0 0 1 10 0 cm /Fm1 Do", form=b"0 0 m 10 0 l S")
pp, _, _ = P.read_pdf(p2)
ok(len(pp) == 1 and pp[0]["pts"] == [(10, 0), (30, 0)], f"Flate + form XObject + cm/Matrix: {pp and pp[0]['pts']}")
p4 = os.path.join(tmp, "r.pdf"); mkpdf(p4, b"0 0 m 10 0 l S", flate=False)
_b = open(p4, "rb").read(); open(p4, "wb").write(_b.replace(b"/Count 1 /MediaBox", b"/Count 1 /Rotate 90 /MediaBox"))
pp, size, _ = P.read_pdf(p4)
ok(size == (100, 200) and pp[0]["pts"] == [(0, 200), (0, 190)], f"/Rotate 90: {size} {pp[0]['pts']}")
# gidiş-dönüş: çizimi PUBLISH ile 1:1 bas, geri al
lo = doc.layouts.new("P1"); lo.page_setup(size=(297, 210), margins=(0, 0, 0, 0), units="mm")
lo.add_line((20, 20), (120, 20)); lo.add_circle((200, 100), 30)
from cadapp import publish
p3 = os.path.join(tmp, "c.pdf"); publish.publish_pdf(ed, p3, ["P1"])
pp, size, _ = P.read_pdf(p3)
ok(abs(size[0] * P.PT_MM - 297) < 0.5 and abs(size[1] * P.PT_MM - 210) < 0.5, f"Qt PDF sayfa boyu {size[0]*P.PT_MM:.1f}×{size[1]*P.PT_MM:.1f} mm")
ln = [p for p in pp if len(p["pts"]) == 2]
L = max((math.dist(*p["pts"]) * P.PT_MM for p in ln), default=0)
ok(abs(L - 100) < 0.5, f"100 mm çizgi geri geldi: {L:.2f} mm")
# komut
for e in list(msp): msp.delete_entity(e)
ed.index.built = False; ed.dim.unit = "mm"
w.editor.dialogRequested.disconnect()
ed.start_tool("pdfimport"); ed.tool.paths, _, _ = P.read_pdf(p1); ed.tool.on_text("50"); ed.tool.on_point((1000, 0))
ents = list(msp)
ok(len(ents) == 3, f"3 nesne eklendi: {[e.dxftype() for e in ents]}")
l0 = [e for e in ents if e.dxftype() == "LINE"][0]
ok(abs(l0.dxf.start.x - (1000 + 10 * P.PT_MM * 50)) < 1e-6 and abs((l0.dxf.end.x - l0.dxf.start.x) - 100 * P.PT_MM * 50) < 1e-6, "ölçek 50 ve ekleme noktası")
ok(l0.dxf.color == 1, "kırmızı → renk 1")
ed.undo(); ok(len(list(msp)) == 0, "geri al")
try:
    P.read_pdf(os.path.join(tmp, "yok.pdf")); ok(False, "")
except OSError:
    ok(True, "eksik dosya hatası")
open(os.path.join(tmp, "x.pdf"), "wb").write(b"nope")
try:
    P.read_pdf(os.path.join(tmp, "x.pdf")); ok(False, "PDF olmayan")
except ValueError:
    ok(True, "PDF olmayan dosya reddedildi")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
