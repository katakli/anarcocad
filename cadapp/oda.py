"""ODA File Converter sarmalayıcısı: DWG <-> DXF dönüşümü ve DWG çıktı doğrulaması."""
import os
import shutil
import subprocess
import sys
import time
import tempfile
from collections import Counter
from pathlib import Path

import ezdxf
from ezdxf import bbox, recover

DWG_VERSION = "ACAD2018"
_HERE = Path(__file__).resolve().parent.parent


class OdaError(RuntimeError):
    pass


class OdaCancelled(OdaError):
    """Kullanıcı dönüştürmeyi iptal etti."""


TIMEOUT = 60                                     # tek dönüşüm için en çok bekleme (sn); takılan ODA programı kilitlemesin


DOWNLOAD_URL = "https://www.opendesign.com/guestfiles/oda_file_converter"
_cache = {"path": None, "source": "", "t": 0.0}


def _settings():
    from PySide6.QtCore import QSettings
    return QSettings("kayin", "cad")


def user_path():
    """Kullanıcının elle seçtiği yol (ayarlarda saklanır) ya da ''."""
    try:
        return str(_settings().value("oda_path", "") or "")
    except Exception:
        return ""


def set_user_path(path):
    """Elle seçilen dönüştürücüyü kaydeder; boş yol kaydı siler. Geçersiz dosyada OdaError."""
    if path:
        p = Path(path)
        if not p.is_file():
            raise OdaError("Dosya bulunamadı.")
        _make_executable(p)
        if not os.access(p, os.X_OK):
            raise OdaError("Dosya çalıştırılabilir değil (chmod +x gerekebilir).")
    _settings().setValue("oda_path", str(path or ""))
    _cache["path"], _cache["t"] = None, 0.0


def _make_executable(p):
    """İndirilen AppImage'ın çalıştırma izni yoksa verir (yalnız kullanıcının kendi dosyası)."""
    try:
        if p.is_file() and not os.access(p, os.X_OK) and ("ODAFileConverter" in p.name or p.suffix == ".AppImage"):
            p.chmod(p.stat().st_mode | 0o111)
    except OSError:
        pass


def _scan_dirs():
    home = Path.home()
    dirs = [home / "Downloads", home / "İndirilenler", home / "Applications", home / ".local" / "bin", home / "bin",
            home / ".local" / "share" / "AnarcoCAD" / "oda", _HERE / "oda_dl", Path("/opt"), Path("/usr/local/bin"), Path("/usr/bin")]
    try:
        import subprocess as sp
        xdg = sp.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=2).stdout.strip()
        if xdg:
            dirs.insert(0, Path(xdg))
    except Exception:
        pass
    return dirs


def _win_dirs():
    """Windows: ODA File Converter'ın varsayılan kurulum yerleri."""
    out = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if base:
            out += sorted(Path(base).glob("ODA/ODAFileConverter*"), reverse=True)
            out += sorted(Path(base).glob("ODAFileConverter*"), reverse=True)
    return out


def candidates():
    """(yol, kaynak) çiftleri; öncelik sırasıyla: ortam değişkeni, kullanıcının seçtiği, PATH, bilinen klasörlerdeki dosyalar."""
    env = os.environ.get("ODA_CONVERTER")
    if env:
        yield Path(env), "ODA_CONVERTER ortam değişkeni"
    up = user_path()
    if up:
        yield Path(up), "elle seçildi"
    for name in ("ODAFileConverter", "oda-file-converter", "ODAFileConverter.AppImage", "ODAFileConverter.exe"):
        w = shutil.which(name)
        if w:
            yield Path(w), "PATH"
    for d in _scan_dirs() + (_win_dirs() if sys.platform.startswith("win") else []):
        if not d.is_dir():
            continue
        try:
            found = sorted(list(d.glob("ODAFileConverter*.AppImage")) + list(d.glob("ODAFileConverter*.exe")) + list(d.glob("ODAFileConverter_*/ODAFileConverter"))
                           + list(d.glob("ODAFileConverter")) + list(d.glob("oda*/ODAFileConverter*")), reverse=True)
        except OSError:
            continue
        for f in found:
            if f.is_file() and f.suffix.lower() not in (".deb", ".rpm", ".zip", ".gz", ".txt"):
                yield f, f"otomatik bulundu ({d})"


def find_converter(rescan=False):
    """ODA File Converter yolunu bulur; bulamazsa None. Sonuç önbelleğe alınır; bulunamazsa her çağrıda (en çok 2 sn'de bir) yeniden aranır,
    yani ODA sonradan kurulunca uygulamayı yeniden başlatmaya gerek kalmaz."""
    p = _cache["path"]
    if p and not rescan and Path(p).is_file() and os.access(p, os.X_OK):
        return p
    if not rescan and p is None and time.time() - _cache["t"] < 2.0:
        return None
    _cache["path"], _cache["source"], _cache["t"] = None, "", time.time()
    for c, why in candidates():
        _make_executable(c)
        if c.is_file() and os.access(c, os.X_OK):
            _cache["path"], _cache["source"] = str(c), why
            return str(c)
    return None


def info():
    """{'path', 'source', 'version'} — bulunamadıysa path None."""
    p = find_converter()
    ver = ""
    if p:
        import re
        m = re.search(r"(\d+\.\d+(?:\.\d+)*)", Path(p).name) or re.search(r"(\d+\.\d+(?:\.\d+)*)", Path(p).parent.name)
        ver = m.group(1) if m else ""
    return {"path": p, "source": _cache["source"], "version": ver}


def self_test(tick=None):
    """Küçük bir DXF'i DWG'ye ve geri çevirerek ODA'nın gerçekten çalıştığını sınar. (başarılı mı, ileti, saniye)."""
    t0 = time.time()
    try:
        with tempfile.TemporaryDirectory(prefix="oda_test_") as tmp:
            doc = ezdxf.new("R2018")
            doc.modelspace().add_line((0, 0), (10, 10))
            src = Path(tmp) / "test.dxf"
            doc.saveas(str(src))
            dwg = convert(src, Path(tmp) / "dwg", DWG_VERSION, "DWG", tick)
            back = convert(dwg, Path(tmp) / "back", DWG_VERSION, "DXF", tick)
            n = sum(1 for e in recover.readfile(str(back))[0].modelspace() if e.dxftype() == "LINE")
        if n != 1:
            return False, "Dönüştürme çalıştı ama sonuç beklenenden farklı.", time.time() - t0
        return True, "DWG ↔ DXF dönüştürme çalışıyor.", time.time() - t0
    except Exception as ex:
        return False, str(ex), time.time() - t0


def _kill(proc):
    """ODA'yı (ve başlattığı alt süreçleri) sonlandırır."""
    try:
        if os.name == "posix":
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (OSError, ProcessLookupError):
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def _run(cmd, tick, timeout=None):
    """subprocess.run gibi; tick verilmişse beklerken onu çağırır. tick bir istisna fırlatırsa (ör. OdaCancelled)
    ODA öldürülür ve istisna yukarı geçer. Zaman aşımında da ODA öldürülür."""
    timeout = TIMEOUT if timeout is None else timeout
    env = dict(os.environ)
    if sys.platform.startswith("linux"):
        env["QT_QPA_PLATFORM"] = "xcb"          # ODA (Qt tabanlı) Wayland yerine xcb ile çalışır
    kw = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}       # Windows: konsol penceresi açılmasın
    if os.name == "posix":
        kw["start_new_session"] = True           # öldürürken tüm süreç grubu gitsin
    with tempfile.TemporaryFile("w+") as out, tempfile.TemporaryFile("w+") as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=err, text=True, env=env, **kw)
        t0 = time.time()
        try:
            while proc.poll() is None:
                if time.time() - t0 > timeout:
                    raise subprocess.TimeoutExpired(cmd, timeout)
                if tick:
                    tick()
                time.sleep(0.05)
        except BaseException:
            _kill(proc)
            raise
        out.seek(0), err.seek(0)
        return subprocess.CompletedProcess(cmd, proc.returncode, out.read(), err.read())


def _appimage_dir(exe):
    """AppImage'ın kalıcı açılmış kopyasının klasörü (sürüm değişince yenisi)."""
    st = Path(exe).stat()
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "cadapp" / "oda"
    return base, base / f"{st.st_size}-{int(st.st_mtime)}"


def _launcher(exe):
    """ODA'yı çalıştıracak komutun başı. AppImage bir kez kalıcı olarak açılır (~0,5 sn, ~380 MB disk);
    eskiden her dönüşümde --appimage-extract-and-run ile /tmp'ye (RAM) yeniden açılıyordu."""
    if not exe.endswith(".AppImage") or os.name != "posix":
        return [exe]
    try:
        base, target = _appimage_dir(exe)
        app_run = target / "squashfs-root" / "AppRun"
        if app_run.is_file() and os.access(app_run, os.X_OK):
            return [str(app_run)]
        base.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix="extract_", dir=base))
        r = subprocess.run([exe, "--appimage-extract"], cwd=work, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=TIMEOUT)
        if r.returncode == 0 and (work / "squashfs-root" / "AppRun").is_file():
            try:
                work.rename(target)                  # aynı anda iki süreç açtıysa ilki kazanır
            except OSError:
                pass
        shutil.rmtree(work, ignore_errors=True)
        if app_run.is_file():
            for old in base.iterdir():               # eski sürümlerin açılmış kopyaları
                if old != target and not old.name.startswith("extract_"):
                    shutil.rmtree(old, ignore_errors=True)
            return [str(app_run)]
    except (OSError, subprocess.SubprocessError):
        pass
    return [exe, "--appimage-extract-and-run"]


def convert(src, out_dir, version, fmt, tick=None):
    """Tek dosyayı dönüştürür; çıktı dosyasının yolunu döndürür. tick: beklerken ~50 ms'de bir çağrılır (arayüz canlı kalsın)."""
    exe = find_converter()
    if not exe:
        raise OdaError("ODA File Converter bulunamadı. Dosya menüsü → “DWG desteği (ODA)…” ile kurulumu yapın ya da DXF kullanın.")
    src = Path(src)
    with tempfile.TemporaryDirectory(prefix="oda_in_") as in_dir:
        shutil.copy2(src, Path(in_dir) / src.name)
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        cmd = _launcher(exe) + [in_dir, str(out_dir), version, fmt.upper(), "0", "1"]
        try:
            r = _run(cmd, tick)
        except subprocess.TimeoutExpired:
            raise OdaError(f"ODA File Converter {TIMEOUT} sn içinde yanıt vermedi ({src.name}); işlem durduruldu. "
                           "Dosya bozuk olabilir ya da ODA takılmış olabilir.") from None
    out = Path(out_dir) / (src.stem + "." + fmt.lower())
    if r.returncode != 0 or not out.is_file():
        raise OdaError(f"Dönüştürme başarısız ({src.name}): {(r.stderr or r.stdout).strip()[:300]}")
    return out


def dwg_to_dxf(dwg, out_dir, tick=None):
    return convert(dwg, out_dir, DWG_VERSION, "DXF", tick)


def dxf_to_dwg(dxf, out_dir, tick=None):
    return convert(dxf, out_dir, DWG_VERSION, "DWG", tick)


# ---- doğrulama ----
def summarize(path):
    doc, auditor = recover.readfile(str(path))
    msp = doc.modelspace()
    ext = bbox.extents(msp, fast=True) if len(msp) else None
    return {
        "entities": Counter(e.dxftype() for e in msp),
        "layers": sorted(l.dxf.name for l in doc.layers),
        "blocks": sorted(b.name for b in doc.blocks if not b.name.startswith(("*", "_"))),
        "layouts": sorted(doc.layouts.names()),
        "errors": len(auditor.errors),
        "extents": None if ext is None or not ext.has_data else (tuple(ext.extmin)[:2], tuple(ext.extmax)[:2]),
    }


def compare(before, after, rel_tol=1e-3):
    """İki özet arasındaki farkları Türkçe cümleler olarak döndürür (boş liste = tutarlı)."""
    problems = []
    if before["entities"] != after["entities"]:
        diff = {k: (before["entities"].get(k, 0), after["entities"].get(k, 0))
                for k in set(before["entities"]) | set(after["entities"])
                if before["entities"].get(k, 0) != after["entities"].get(k, 0)}
        problems.append("Nesne sayıları değişti (tür: önce→sonra): " + ", ".join(f"{k}: {a}→{b}" for k, (a, b) in sorted(diff.items())))
    for key, ad in (("layers", "Katman"), ("blocks", "Blok"), ("layouts", "Düzen (layout)")):
        lost = set(before[key]) - set(after[key])
        if lost:
            problems.append(f"{ad} kayboldu: {', '.join(sorted(lost))}")
    if after["errors"] > before["errors"]:
        problems.append(f"Dosya denetiminde yeni hata var ({before['errors']}→{after['errors']})")
    if before["extents"] and after["extents"]:
        (bx0, by0), (bx1, by1) = before["extents"]
        (ax0, ay0), (ax1, ay1) = after["extents"]
        tol = rel_tol * max(bx1 - bx0, by1 - by0, 1.0)
        if max(abs(bx0 - ax0), abs(by0 - ay0), abs(bx1 - ax1), abs(by1 - ay1)) > tol:
            problems.append("Çizim sınırları (extents) değişti")
    elif bool(before["extents"]) != bool(after["extents"]):
        problems.append("Çizim sınırları (extents) değişti")
    return problems


def write_dwg_checked(dxf_path, work_dir, tick=None):
    """DXF'i DWG'ye çevirir, geri okuyup karşılaştırır.
    (dwg_yolu, sorunlar) döndürür; sorunlar boşsa DWG güvenilirdir."""
    work = Path(work_dir)
    dwg = dxf_to_dwg(dxf_path, work / "dwg", tick)
    back = dwg_to_dxf(dwg, work / "back", tick)
    return dwg, compare(summarize(dxf_path), summarize(back))
