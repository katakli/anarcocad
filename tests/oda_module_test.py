"""ODA modülü: otomatik tanıma, elle yol, kurulum sonrası yeniden başlatmadan algılama, gerçek dönüştürme sınaması."""
import os, sys, tempfile, stat, shutil
from pathlib import Path
home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home); os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
os.environ["PATH"] = "/usr/bin:/bin"; os.environ.pop("ODA_CONVERTER", None)
from PySide6.QtWidgets import QApplication
from cadapp import oda
oda._HERE = home / "yok"                        # projedeki oda_dl'yi gizle
app = QApplication([])
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)
ok(oda.find_converter(rescan=True) is None, "hiçbir yerde ODA yokken None")
ok(oda.info()["path"] is None, "info: yol yok")
# kullanıcı İndirilenler'e AppImage indirir (çalıştırma izni yok) → otomatik tanınmalı ve chmod edilmeli
dl = home / "İndirilenler"; dl.mkdir()
f = dl / "ODAFileConverter_QT6_lnxX64_8.3dll_26.10.AppImage"; f.write_text("#!/bin/sh\necho merhaba\n"); f.chmod(0o644)
oda._cache["t"] = 0.0
p = oda.find_converter()
ok(p == str(f) and os.access(f, os.X_OK), f"İndirilenler'deki AppImage tanındı ve çalıştırılabilir yapıldı ({p})")
i = oda.info(); ok(i["version"].startswith("8.3") or i["version"].startswith("26"), f"sürüm okundu ({i['version']})")
# elle seçilen yol önceliklidir
other = home / "bin_x"; other.write_text("#!/bin/sh\n"); other.chmod(0o755)
oda.set_user_path(str(other)); ok(oda.find_converter() == str(other) and oda.info()["source"] == "elle seçildi", "elle seçilen yol öncelikli")
try:
    oda.set_user_path(str(home / "olmayan")); ok(False, "olmayan dosya reddedilmedi")
except oda.OdaError:
    ok(True, "olmayan dosya reddedildi")
oda.set_user_path(""); ok(oda.find_converter(rescan=True) == str(f), "yol silinince otomatik taramaya döndü")
# kurulum sonrası yeniden başlatmadan algılama
f.unlink(); oda._cache["t"] = 0.0; ok(oda.find_converter(rescan=True) is None, "dosya kalkınca algı kayboldu")
(home / "Applications").mkdir(); g = home / "Applications" / "ODAFileConverter.AppImage"; g.write_text("#!/bin/sh\n"); g.chmod(0o755)
oda._cache["t"] = 0.0; ok(oda.find_converter() == str(g), "sonradan kurulan ODA yeniden başlatmadan tanındı")
# arayüz
from cadapp.odadialog import OdaDialog
d = OdaDialog(); d.show(); app.processEvents(); ok("Hazır" in d.status.text(), "ayar penceresi durumu gösterdi")
# gerçek ODA ile uçtan uca sınama (varsa)
real = Path("/home/kayin/cad/oda_dl/ODAFileConverter.AppImage")
if real.is_file():
    g.unlink(); oda.set_user_path(str(real)); ok(oda.find_converter() == str(real), "gerçek ODA elle seçildi")
    r, msg, secs = oda.self_test(); ok(r, f"gerçek ODA sınaması: {msg} ({secs:.1f} sn)")
print("HATA SAYISI", fails); sys.exit(1 if fails else 0)
