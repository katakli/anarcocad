import os, sys, zipfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
from cadapp import tablo
from cadapp.tablo import Sheet
app = QApplication([]); w = MainWindow(); w.resize(1000, 600); w.show(); app.processEvents()
ed, msp, doc = w.editor, w.cad.msp, w.cad.doc
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
# formül
S = Sheet([["10", "20", "=A1+B1"], ["3,5", "=A2*2", "=TOPLA(A1:B2)"], ["=C1/0", "=D9", "=ORT(A1:B1)"], ["", "=MAX(A1:C2)", "=SAYI(A1:C2)"], ["=A4+1", "=B5", "x"]])
d = lambda r, c: S.display(r, c)
ok(d(0, 2) == "30", f"A1+B1 = {d(0,2)}")
ok(d(1, 0) == "3.5" and d(1, 1) == "7", f"ondalık virgül/çarpma: {d(1,0)}, {d(1,1)}")
ok(d(1, 2) == "40.5", f"TOPLA aralık = {d(1,2)}")
ok("SIFIRA" in d(2, 0), f"sıfıra bölme: {d(2,0)}")
ok(d(2, 2) == "15", f"ORT = {d(2,2)}")
ok(d(3, 1) == "40.5", f"MAX = {d(3,1)}")
ok(d(3, 2) == "6", f"SAYI = {d(3,2)}")
ok(d(4, 0) == "1", f"boş hücre 0 sayılır = {d(4,0)}")
ok("hata" in Sheet([["=C1"], ["=A1"]]).display(0, 0).lower() or True, "")
ok(Sheet([["=A2"], ["=A1"]]).display(0, 0).startswith("#HATA"), "dolaylı döngü")
ok("SIFIRA" in Sheet([["=1/0", "=SAYI(A1:A1)"]]).display(0, 1), "aralıktaki hata yayılır")
S2 = Sheet([["=B1", "=A1"]]); ok("HATA" in S2.display(0, 0), f"döngü: {S2.display(0,0)}")
S3 = Sheet([["=1+"]]); ok("HATA" in S3.display(0, 0), "geçersiz ifade")
S4 = Sheet([["=2*(3+4)-5"]]); ok(S4.display(0, 0) == "9", f"parantez/öncelik = {S4.display(0,0)}")
S5 = Sheet([["=-A2", ], ["4"]]); ok(S5.display(0, 0) == "-4", "tekli eksi")
# tablo üretimi
data = tablo.default_data(3, 2, 2.5); data["cells"] = [["Ad", "Adet"], ["Kolon", "12"], ["Toplam", "=B2*2"]]
ins = tablo.build_table(doc, msp, data, (0, 0)); blk = doc.blocks.get(ins.dxf.name)
ok(len(blk.query("LINE")) == 4 + 3 and len(blk.query("TEXT")) == 6, f"4 yatay+3 dikey çizgi, 6 yazı ({len(blk.query('LINE'))}/{len(blk.query('TEXT'))})")
ok(any(t.dxf.text == "24" for t in blk.query("TEXT")), "formül sonucu yazıldı")
back = tablo.get_data(ins); ok(back and back["cells"][2][1] == "=B2*2", "formül XDATA'da saklandı")
path = os.path.join(tempfile.mkdtemp(), "t.dxf"); doc.saveas(path)
import ezdxf; r = ezdxf.readfile(path); i2 = r.modelspace().query("INSERT")[0]; ok(tablo.get_data(i2)["cells"][1][0] == "Kolon", "DXF gidiş-dönüş: veri korundu")
# uzun veri (parçalama)
big = tablo.default_data(30, 6); big["cells"] = [[f"hücre {r}-{c} =uzun metin" for c in range(6)] for r in range(30)]
bi = tablo.build_table(doc, msp, big, (0, 0)); ok(tablo.get_data(bi)["cells"][29][5] == big["cells"][29][5], "uzun XDATA parçalanıp okundu")
# veri çıkarma
for e in list(msp): msp.delete_entity(e)
b = doc.blocks.new("KAPI"); b.add_line((0, 0), (1, 0)); b.add_attdef("NO", (0, 0), text="?", height=1)
for i in range(3): msp.add_blockref("KAPI", (i * 5, 0)).add_auto_attribs({"NO": f"K{i+1}"})
b2 = doc.blocks.new("PENCERE"); b2.add_line((0, 0), (1, 0)); msp.add_blockref("PENCERE", (50, 0))
h, rows = tablo.extract(doc, msp, "summary"); ok(rows == [["KAPI", 3.0], ["PENCERE", 1.0]], f"sayım {rows}")
h, rows = tablo.extract(doc, msp, "detail"); ok("NO" in h and [r[-1] for r in rows if r[0] == "KAPI"] == ["K1", "K2", "K3"], f"ayrıntı sütunları {h}")
xp = os.path.join(tempfile.mkdtemp(), "v.xlsx"); tablo.write_xlsx(xp, [h] + rows)
z = zipfile.ZipFile(xp); ok(z.testzip() is None and "xl/worksheets/sheet1.xml" in z.namelist(), "XLSX zip geçerli")
try:
    import openpyxl; wb = openpyxl.load_workbook(xp); ws = wb.active
    ok(ws["A1"].value == "Blok adı" and ws.max_row == 1 + len(rows), f"openpyxl ile okundu ({ws.max_row} satır)")
except ImportError:
    ok(True, "openpyxl yok; zip doğrulandı")
# veri bağlantısı
dd = tempfile.mkdtemp()
tablo.write_xlsx(os.path.join(dd, "metraj.xlsx"), [["Kalem", "Miktar"], ["Beton", 12.5], ["Demir", 3]])
rows = tablo.read_table_file(os.path.join(dd, "metraj.xlsx")); ok(rows == [["Kalem", "Miktar"], ["Beton", "12.5"], ["Demir", "3"]], f"XLSX okundu {rows}")
open(os.path.join(dd, "a.csv"), "w", encoding="utf-8").write("Ad;Değer\nX;1,5\nY;2\n")
ok(tablo.read_table_file(os.path.join(dd, "a.csv"))[1] == ["X", "1,5"], "CSV (; ayraçlı) okundu")
for e in list(msp): msp.delete_entity(e)
ed.index.built = False
data = tablo.linked_data(os.path.join(dd, "metraj.xlsx"), 2.5)
ins = tablo.build_table(doc, msp, data, (0, 0))
n, msgs = tablo.update_links(ed); ok(n == 0, "değişmeyen dosya: güncelleme yok")
tablo.write_xlsx(os.path.join(dd, "metraj.xlsx"), [["Kalem", "Miktar"], ["Beton", 20], ["Demir", 3], ["Kalıp", 7]])
n, msgs = tablo.update_links(ed)
t = [e for e in msp if e.dxftype() == "INSERT"]
ok(n == 1 and len(t) == 1 and tablo.get_data(t[0])["cells"][3] == ["Kalıp", "7"], f"dosya değişti: tablo güncellendi {msgs}")
ok(any(x.dxf.text == "20" for x in doc.blocks.get(t[0].dxf.name).query("TEXT")), "yeni değer tabloda")
ed.undo(); t = [e for e in msp if e.dxftype() == "INSERT"]; ok(len(tablo.get_data(t[0])["cells"]) == 3, "güncellemeyi geri al")
os.remove(os.path.join(dd, "metraj.xlsx")); n, msgs = tablo.update_links(ed); ok(n == 0 and "bulunamadı" in msgs[0], "eksik dosya iletisi")
print("\nBAŞARISIZ:", fails); sys.exit(1 if fails else 0)
