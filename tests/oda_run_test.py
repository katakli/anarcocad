"""ODA çalıştırma: AppImage'ın kalıcı açılması, İptal, zaman aşımı, ısıtıcının durdurulması, açılışta ısıtma olmaması."""
import os, sys, tempfile, subprocess, time, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CACHE_HOME"] = tempfile.mkdtemp(prefix="odacache_")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="odacfg_")
sys.path.insert(0, str(ROOT))
import ezdxf
from PySide6.QtWidgets import QApplication
from cadapp import oda, warmup
from cadapp.busy import BusyBox
app = QApplication([])
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

def oda_procs(marker):
    """marker yolunu komut satırında taşıyan süreçler."""
    out = []
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                if marker.encode() in (d / "cmdline").read_bytes():
                    out.append(int(d.name))
            except OSError:
                pass
    return out

# açılışta ısıtma yok
src = (ROOT / "cadapp" / "__main__.py").read_text()
ok("warm_recent" not in src and "singleShot" not in src and "spawn" not in src, "uygulama açılışı arka plan ısıtmayı başlatmıyor")

# İptal kutusu
box = BusyBox(None, "x.dwg")
try:
    box.tick(); ok(True, "iptal edilmemiş tick sorunsuz")
    box.cancel()
    try:
        box.tick(); ok(False, "iptal sonrası tick istisna vermeli")
    except oda.OdaCancelled:
        ok(True, "iptal sonrası tick OdaCancelled fırlattı")
finally:
    box.close()
ok(QApplication.overrideCursor() is None, "bekleme imleci geri alındı")

exe = oda.find_converter()
if not exe:
    shutil.rmtree(os.environ["XDG_CACHE_HOME"], ignore_errors=True)
    print("ATLANDI  ODA yok"); print("BAŞARISIZ:", fails if fails else "yok"); sys.exit(1 if fails else 0)

# AppImage bir kez kalıcı açılır
cache = Path(os.environ["XDG_CACHE_HOME"]) / "cadapp" / "oda"
t = time.time(); L1 = oda._launcher(exe); t1 = time.time() - t
t = time.time(); L2 = oda._launcher(exe); t2 = time.time() - t
if exe.endswith(".AppImage"):
    ok(L1 == L2 and L1[0].endswith("AppRun") and str(cache) in L1[0], f"AppImage kalıcı açıldı: {L1[0]}")
    ok("--appimage-extract-and-run" not in L1, "her dönüşümde yeniden açma yok")
    ok(t2 < 0.05, f"ikinci çağrı açmadan döndü ({t1:.2f} → {t2:.3f} sn)")
    ok(not [p for p in cache.iterdir() if p.name.startswith("extract_")], "geçici açma klasörü kalmadı")

# dönüştürme çalışıyor
work = Path(tempfile.mkdtemp(prefix="odarun_"))
d = ezdxf.new("R2018")
for i in range(200):
    d.modelspace().add_line((0, i), (100, i))
dxf = work / "t.dxf"; d.saveas(dxf)
t = time.time(); dwg = oda.dxf_to_dwg(dxf, work / "dwg"); ok(dwg.is_file(), f"DXF→DWG ({time.time()-t:.1f} sn)")
dwg_path, problems = oda.write_dwg_checked(dxf, work / "chk", tick=lambda: None)
ok(dwg_path.is_file() and not problems, f"DWG yazma+doğrulama tick ile çalışıyor {problems}")

# İptal: ODA hemen öldürülür
n = {"c": 0}
def cancel_soon():
    n["c"] += 1
    if n["c"] >= 3:
        raise oda.OdaCancelled("iptal")
t = time.time()
try:
    oda.dwg_to_dxf(dwg, work / "c1", cancel_soon); ok(False, "iptal istisnası bekleniyordu")
except oda.OdaCancelled:
    ok(time.time() - t < 3, f"iptal hemen döndü ({time.time()-t:.2f} sn)")
time.sleep(0.3)
ok(not oda_procs(str(cache)), "iptalden sonra ODA süreci kalmadı")

# zaman aşımı: ODA öldürülür, anlaşılır hata
old = oda.TIMEOUT; oda.TIMEOUT = 0.1
try:
    oda.dwg_to_dxf(dwg, work / "c2", lambda: None); ok(False, "zaman aşımı bekleniyordu")
except oda.OdaCancelled:
    ok(False, "zaman aşımı iptal sayılmamalı")
except oda.OdaError as ex:
    ok("yanıt vermedi" in str(ex), f"zaman aşımı iletisi: {str(ex)[:60]}…")
finally:
    oda.TIMEOUT = old
time.sleep(0.3)
ok(not oda_procs(str(cache)), "zaman aşımından sonra ODA süreci kalmadı")

# ısıtıcı durdurulur (arayüz ODA çalıştırmadan önce)
ok(warmup.stop_worker() is False, "çalışan ısıtıcı yokken stop_worker False")
big = work / "big.dxf"
d = ezdxf.new("R2018")
for i in range(60000):
    d.modelspace().add_line((0, i), (100, i))
d.saveas(big)
dwg_big = oda.dxf_to_dwg(big, work / "bigdwg")
proc = subprocess.Popen([sys.executable, "-m", "cadapp", "--warm", str(dwg_big)], cwd=str(ROOT),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
lock = warmup._lock_path()
for _ in range(100):
    if lock.exists():
        break
    time.sleep(0.05)
ok(lock.exists(), "ısıtıcı kilidi aldı")
t = time.time(); stopped = warmup.stop_worker()
try:
    rc = proc.wait(timeout=5)
except subprocess.TimeoutExpired:
    proc.kill(); rc = None
ok(stopped and rc is not None, f"ısıtıcı durduruldu ({time.time()-t:.2f} sn)")
ok(not lock.exists(), "kilit bırakıldı")
time.sleep(0.3)
ok(not oda_procs(str(cache)), "ısıtıcının ODA'sı da kapandı")

shutil.rmtree(work, ignore_errors=True)
shutil.rmtree(os.environ["XDG_CACHE_HOME"], ignore_errors=True)       # açılmış ODA (~380 MB) /tmp'de (RAM) kalmasın
print("BAŞARISIZ:", fails if fails else "yok"); sys.exit(1 if fails else 0)
