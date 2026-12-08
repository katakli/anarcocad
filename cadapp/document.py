"""Açık çizim: ezdxf belgesi + dosya bilgisi. DWG, ODA ile DXF'e çevrilip açılır."""
import hashlib
import os
import pickle
import shutil
import sys
import tempfile
import time
from pathlib import Path

import ezdxf
from ezdxf import recover

from . import oda


CACHE_FORMAT = 4                  # önbellek yapısı değişince artırılır (4: ezdxf sık desen tarama düzeltmesi, eski .rnd hatalı)
CACHE_MIN_SECONDS = 2.5           # bundan hızlı açılan dosyalar önbelleğe alınmaz
CACHE_KEEP = 8                    # en son kullanılan kaç önbellek dosyası saklanır


from .paths import cache_dir  # noqa: E402,F401  (önbellek klasörü platforma göre)


def cache_key(path):
    """Dosya yolu + boyut + değişme zamanı + kütüphane sürümleri; biri değişirse önbellek geçersiz olur."""
    st = Path(path).stat()
    raw = f"{Path(path).resolve()}|{st.st_size}|{st.st_mtime_ns}|{ezdxf.__version__}|{sys.version_info[:3]}|{CACHE_FORMAT}"
    return hashlib.sha1(raw.encode()).hexdigest()


def _read_dxf(path):
    """Önce hızlı okuma; dosya bozuksa onarmalı okumaya (recover) geçer."""
    try:
        return ezdxf.readfile(str(path)), []
    except (ezdxf.DXFError, UnicodeError, ValueError):
        doc, auditor = recover.readfile(str(path))
        return doc, [f"Dosyada {len(auditor.errors)} yapısal hata bulundu; açılırken onarıldı."]


def _cache_load(key):
    f = cache_dir() / f"{key}.pkl"
    if not f.is_file():
        return None
    try:
        with open(f, "rb") as fh:
            doc = pickle.load(fh)
        os.utime(f)                                # son kullanım zamanı (temizlik için)
        return doc
    except Exception:
        f.unlink(missing_ok=True)                  # bozuk/uyumsuz önbellek
        return None


def _render_load(key):
    f = cache_dir() / f"{key}.rnd"
    try:
        with open(f, "rb") as fh:
            return pickle.load(fh)
    except Exception:
        f.unlink(missing_ok=True)
        return None


def _render_store(key, render):
    d = cache_dir()
    tmp = d / f"{key}.rtmp"
    try:
        with open(tmp, "wb") as fh:
            pickle.dump(render, fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(d / f"{key}.rnd")
    except Exception:
        tmp.unlink(missing_ok=True)


def _cache_store(key, doc):
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{key}.{os.getpid()}.tmp"          # arka plan ısıtıcısı ile arayüz aynı anda yazsa çakışmasın
    try:
        with open(tmp, "wb") as fh:
            pickle.dump(doc, fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(d / f"{key}.pkl")
    except Exception:
        tmp.unlink(missing_ok=True)
        return
    old = sorted(d.glob("*.pkl"), key=lambda f: f.stat().st_mtime, reverse=True)[CACHE_KEEP:]
    for f in old:
        f.unlink(missing_ok=True)
        f.with_suffix(".rnd").unlink(missing_ok=True)


class CadDocument:
    def __init__(self, doc, path=None, notes=()):
        self.doc = doc
        self.path = Path(path) if path else None   # kullanıcının gördüğü dosya (.dwg/.dxf)
        self.modified = False
        self.notes = list(notes)                   # açılışta bulunan uyarılar
        self.cache_key = None                      # önbelleğe yazılabilir (yavaş açılmış, dokunulmamış) belge
        self.from_cache = False
        self.render = None                         # önbellekteki çizim kaydı
        self.load_seconds = 0.0

    @property
    def msp(self):
        return self.doc.modelspace()

    @property
    def name(self):
        return self.path.name if self.path else "Adsız.dxf"

    @classmethod
    def new(cls):
        doc = ezdxf.new("R2018", setup=True)
        doc.header["$INSUNITS"] = 4  # milimetre
        for ds in [d.dxf.name for d in doc.dimstyles if d.dxf.name.upper().startswith("EZ")]:   # ezdxf'in örnek ölçü ve yazı stilleri
            doc.dimstyles.remove(ds)
        for st in [s.dxf.name for s in doc.styles if s.dxf.name != "Standard"]:
            doc.styles.remove(st)
        doc.styles.get("Standard").dxf.font = "arial.ttf"
        from .props import _ISO
        for lt in doc.linetypes:                       # ezdxf'in kesik çizgi desenleri çok kısa boşluklu; AutoCAD'in (acadiso) desenleri
            iso = _ISO.get(lt.dxf.name.upper())
            if iso:
                lt.setup_pattern([sum(abs(v) for v in iso)] + iso, sum(abs(v) for v in iso))
        return cls(doc)

    @classmethod
    def open(cls, path, progress=None, tick=None):
        """progress(metin): aşama bildirimi; tick(): uzun beklemelerde arayüzü canlı tutmak için."""
        say = progress or (lambda _m: None)
        path = Path(path)
        ext = path.suffix.lower()
        if ext not in (".dwg", ".dxf"):
            raise ValueError(f"Desteklenmeyen dosya türü: {ext}")
        t0 = time.time()
        key = cache_key(path)
        cached = _cache_load(key)
        if cached is not None:
            say("Önbellekten açılıyor…")
            cad = cls(cached, path)
            cad.from_cache = True
            cad.render = _render_load(key)             # (anahtar, Player) ya da None
            cad.load_seconds = time.time() - t0
            return cad
        if ext == ".dwg":
            with tempfile.TemporaryDirectory(prefix="cad_open_") as tmp:
                say("DWG, DXF'e dönüştürülüyor (ODA)…")
                dxf = oda.dwg_to_dxf(path, tmp, tick)
                say("Çizim okunuyor…")
                if tick:
                    tick()
                doc, notes = _read_dxf(dxf)
        else:
            say("Çizim okunuyor…")
            if tick:
                tick()
            doc, notes = _read_dxf(path)
        cad = cls(doc, path, notes)
        cad.load_seconds = time.time() - t0
        cad.cache_key = key
        return cad

    def store_cache(self, render=None):
        """Dokunulmamış belgeyi (ve varsa çizim kaydını) önbelleğe yazar; çağıran, belgenin hâlâ değişmemiş olduğunu garanti etmeli."""
        if self.cache_key and not self.modified and not self.from_cache:
            _cache_store(self.cache_key, self.doc)
            if render is not None:
                _render_store(self.cache_key, render)
            self.cache_key = None

    def purge_dim_blocks(self):
        """Hiçbir ölçünün kullanmadığı anonim ölçü bloklarını (*D…) siler; silinen sayısını döndürür.
        Geri al/yinele yığını bu bloklara bağlı değil (ölçü kopyası içeriğini kendi taşır), güvenle silinir."""
        doc = self.doc
        used = set()
        for container in (*doc.layouts, *doc.blocks):
            for e in container:
                if e.dxftype() == "DIMENSION":
                    used.add(e.dxf.get("geometry", ""))
        orphans = [b.name for b in doc.blocks if b.name.upper().startswith("*D") and b.name not in used]
        for name in orphans:
            doc.blocks.delete_block(name, safe=False)
        return len(orphans)

    def save_dxf(self, path):
        from . import xref
        self.purge_dim_blocks()
        with xref.stripped(self.doc):                # xref bloklarında yalnız yol saklanır
            self.doc.saveas(str(path))
        self.path, self.modified = Path(path), False

    def prepare_dwg(self, tick=None):
        """Geçici DXF yazar, ODA ile DWG üretir ve doğrular.
        (geçici_klasör, dwg_yolu, sorunlar) döndürür; çağıran klasörü silmelidir."""
        tmp = tempfile.mkdtemp(prefix="cad_save_")
        try:
            dxf = Path(tmp) / (self.path.stem if self.path else "cizim")
            dxf = dxf.with_suffix(".dxf")
            self.purge_dim_blocks()
            from . import xref
            with xref.stripped(self.doc):
                self.doc.saveas(str(dxf))
            dwg, problems = oda.write_dwg_checked(dxf, tmp, tick)
            return tmp, dwg, problems
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    def commit_dwg(self, dwg_tmp, target):
        shutil.copy2(dwg_tmp, target)
        self.path, self.modified = Path(target), False
