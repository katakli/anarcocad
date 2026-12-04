"""Son dosyalar + arka plan önbellek ısıtma."""
import os, sys, tempfile, subprocess, time
from pathlib import Path
home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home); os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
os.environ.pop("XDG_CACHE_HOME", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ezdxf
from cadapp import warmup
from cadapp.document import CadDocument, cache_key
fails = 0
def ok(c, m):
    global fails; fails += (not c); print(("TAMAM  " if c else "HATA   ") + m)

# son dosyalar
fs = []
for i in range(10):
    d = ezdxf.new(); d.modelspace().add_line((0, 0), (i + 1, 1)); p = home / f"c{i}.dxf"; d.saveas(p); fs.append(p)
for p in fs: warmup.add_recent(p)
r = warmup.recent_files()
ok(len(r) == warmup.RECENT_MAX and r[0] == str(fs[-1]), f"liste {warmup.RECENT_MAX} ile sınırlı, en yeni başta")
warmup.add_recent(fs[5]); ok(warmup.recent_files()[0] == str(fs[5]) and len(warmup.recent_files()) == warmup.RECENT_MAX, "yeniden eklenen başa taşındı, tekrar yok")
fs[9].unlink(); ok(str(fs[9]) not in warmup.recent_files(), "silinen dosya listeden düştü")
warmup.clear_recent(); ok(warmup.recent_files() == [], "liste temizlendi")

# ısıtma: önbelleği yoksa yazar, varsa dokunmaz, küçük dosya eşiğin altındaysa yazmaz
from cadapp.document import CACHE_MIN_SECONDS
ok(warmup.warm_files([fs[0]]) == 0, f"hızlı açılan dosya (< {CACHE_MIN_SECONDS} sn) önbelleğe alınmaz")
ok(warmup.warm_files([fs[0]], min_seconds=0) == 1, "eşik 0 iken yazıldı")
c = CadDocument.open(fs[0]); ok(c.from_cache, "ısıtılan dosya önbellekten açıldı")
ok(warmup.warm_files([fs[0]], min_seconds=0) == 0, "önbelleği olan dosya yeniden işlenmedi")
ok(warmup.warm_files([home / "yok.dxf", home / "x.txt"], min_seconds=0) == 0, "olmayan / yanlış tür atlandı")
bad = home / "bozuk.dxf"; bad.write_text("saçma"); msgs = []
ok(warmup.warm_files([bad], min_seconds=0, say=msgs.append) == 0 and msgs, "bozuk dosya hata vermeden atlandı")

# kilit
ok(warmup._acquire_lock(), "kilit alındı"); ok(not warmup._acquire_lock(), "ikinci kilit reddedildi")
old = time.time() - 3600; os.utime(warmup._lock_path(), (old, old)); ok(warmup._acquire_lock(), "ölü kilit devralındı")
warmup._release_lock(); ok(not warmup._lock_path().exists(), "kilit bırakıldı")

# gerçek ayrı süreç (--warm) ve DWG (ODA varsa)
sample = Path("/home/kayin/İndirilenler/sample1.dwg")
from cadapp import oda
if sample.is_file() and oda.find_converter():
    key = cache_key(sample)
    ok(not (warmup._cache_path(key)).is_file(), "sample1.dwg önbelleği başta yok")
    env = dict(os.environ)
    code = ("import sys; sys.path.insert(0, %r); from cadapp import warmup; warmup.warm_files(sys.argv[1:], min_seconds=0)" % str(Path(__file__).resolve().parent.parent))
    t = time.time(); rc = subprocess.run([sys.executable, "-I", "-c", code, str(sample)], env=env, timeout=120).returncode
    ok(rc == 0 and warmup._cache_path(key).is_file(), f"ayrı süreç DWG önbelleğini yazdı ({time.time()-t:.1f} sn)")
    t = time.time(); c = CadDocument.open(sample); ok(c.from_cache, f"sonra önbellekten açıldı ({time.time()-t:.2f} sn)")
    # gerçek --warm girişi
    ok(warmup.spawn([sample]) is True, "spawn başlatıldı")
else:
    print("ATLANDI  ODA ya da örnek DWG yok")
print("BAŞARISIZ:", fails if fails else "yok"); sys.exit(1 if fails else 0)
