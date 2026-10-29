"""CTB okuyucu: AutoCAD'in bilinen dosya yapısına göre kurulan örnek dosyalarla (gerçek bir .ctb ile denenmedi)."""
import os, struct, sys, tempfile, zlib
from pathlib import Path
from cadapp import pentable
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
def style(i, color, lw):
    return f' {i}{{\n  name="Color_{i+1}"\n  localized_name="Color_{i+1}"\n  description=""\n  color={color}\n  mode_color=-1006632961\n  color_policy=1\n  physical_pen_number=0\n  virtual_pen_number=0\n  screen=100\n  linepattern_size=0.5\n  linetype=31\n  adaptive_linetype=TRUE\n  lineweight={lw}\n  fill_style=73\n  end_style=4\n  join_style=5\n }}\n'
red = (0xC2 << 24 | 0x000000) - (1 << 32)       # siyah: 0xC2000000 işaretli
text = 'description=""\naci_table_available=TRUE\nscale_factor=1.0\napply_factor=FALSE\ncustom_lineweight_display_units=0\naci_table{\n 0="Color_1"\n 1="Color_2"\n 2="Color_3"\n}\nplot_style{\n'
text += style(0, red, 6) + style(1, -1006632961, 0) + style(2, (0xC2 << 24 | 0x00FF00) - (1 << 32), 3)
text += '}\ncustom_lineweight_table{\n 0=0.000000\n 1=0.050000\n 2=0.090000\n 3=0.130000\n 4=0.150000\n 5=0.180000\n 6=0.250000\n}\n'
raw = text.encode("latin-1"); comp = zlib.compress(raw)
d = tempfile.mkdtemp()
hdr = b"PIAFILEVERSION_2.0,CTBVER1,compress\r\npmzlibcodec" + struct.pack("<III", zlib.adler32(raw), len(raw), len(comp))
Path(d, "Siyah.ctb").write_bytes(hdr + comp)
t = pentable.PenTable.load(Path(d, "Siyah.ctb"))
ok(t.name == "Siyah", "ad dosya adından")
ok(t.get(1) == ("#000000", 0.25), f"renk 1: siyah, 0,25 mm {t.get(1)}")
ok(t.get(2) == (None, None), f"renk 2: nesne rengi/kalınlığı {t.get(2)}")
ok(t.get(3) == ("#00ff00", 0.13), f"renk 3: yeşil, 0,13 mm {t.get(3)}")
Path(d, "duz.ctb").write_bytes(b"PIAFILEVERSION_2.0,CTBVER1\r\n" + raw)       # sıkıştırılmamış varyant
ok(pentable.load_ctb(Path(d, "duz.ctb")).get(1) == ("#000000", 0.25), "sıkıştırılmamış dosya")
Path(d, "bozuk.ctb").write_bytes(b"merhaba")
try:
    pentable.load_ctb(Path(d, "bozuk.ctb")); ok(False, "bozuk dosya hata vermedi")
except ValueError:
    ok(True, "bozuk dosya anlaşılır hata verir")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
