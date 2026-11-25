"""Son dosyalar listesi ve arka planda önbellek ısıtma.

Yavaş açılan DWG'lerin (ODA + okuma ~20 sn) önbelleği, dosya kaydedilince ayrı bir düşük öncelikli
süreçte hazırlanır; kullanıcı dosyayı yeniden açtığında beklemez. Uygulama açılışında kendiliğinden
ısıtma YAPILMAZ (kullanıcı DXF açtığında bile arka planda ODA çalışıyor, makineyi yoruyordu).
Arayüz kendisi ODA çalıştıracağı zaman stop_worker() ile çalışan ısıtıcıyı durdurur.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

RECENT_MAX = 8
LOCK_STALE_SECONDS = 20 * 60          # bu kadar süre önce alınmış kilit ölü sayılır


def _settings():
    from PySide6.QtCore import QSettings
    return QSettings("kayin", "cad")


def recent_files():
    """Var olan son dosyalar, en yeni başta."""
    raw = _settings().value("recent_files", [])
    if isinstance(raw, str):
        raw = [raw]
    return [p for p in (raw or []) if Path(p).is_file()]


def add_recent(path):
    path = str(Path(path).resolve())
    items = [p for p in (_settings().value("recent_files", []) or []) if p != path]
    _settings().setValue("recent_files", [path] + items[:RECENT_MAX - 1])


def clear_recent():
    _settings().setValue("recent_files", [])


# ---- ısıtıcı süreç ----
def _lock_path():
    from .paths import cache_dir
    return cache_dir() / "warm.lock"


def _acquire_lock():
    lock = _lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime < LOCK_STALE_SECONDS:
                    return False
                lock.unlink()                       # ölü kilit
            except OSError:
                return False
    return False


def _release_lock():
    try:
        _lock_path().unlink()
    except OSError:
        pass


def warm_files(paths, min_seconds=None, say=None):
    """Önbelleği olmayan dosyaları açıp önbelleğe yazar; yazılan dosya sayısını döndürür. Süreç içinde çalışır."""
    from . import oda
    from .document import CACHE_MIN_SECONDS, CadDocument, _cache_load, cache_key
    min_seconds = CACHE_MIN_SECONDS if min_seconds is None else min_seconds
    done = 0
    for p in paths:
        p = Path(p)
        try:
            if p.suffix.lower() not in (".dwg", ".dxf") or not p.is_file():
                continue
            if p.suffix.lower() == ".dwg" and not oda.find_converter():
                continue
            key = cache_key(p)
            if (_cache_path(key)).is_file():
                continue
            cad = CadDocument.open(p)
            if cad.cache_key and cad.load_seconds >= min_seconds:
                cad.store_cache(None)               # çizim kaydı (.rnd) ilk açılışta yazılır
                done += 1
                if say:
                    say(f"önbelleğe alındı: {p.name}")
        except Exception as ex:                     # ısıtma hiçbir zaman sessizce de olsa uygulamayı bozmamalı
            if say:
                say(f"atlandı: {p.name}: {ex}")
    return done


def _cache_path(key):
    from .paths import cache_dir
    return cache_dir() / f"{key}.pkl"


def run_worker(paths):
    """`--warm dosya…` ile çağrılan süreç: tek kopya, düşük işlemci ve disk önceliği."""
    if not _acquire_lock():
        return 0
    try:
        try:
            import signal
            signal.signal(signal.SIGTERM, lambda *_a: sys.exit(0))   # stop_worker: finally'ler çalışsın, ODA da öldürülsün
        except (AttributeError, ValueError):
            pass
        try:
            os.nice(19)
        except (AttributeError, OSError):
            pass
        _idle_io()
        warm_files(paths)
    finally:
        _release_lock()
    return 0


def _idle_io():
    """Linux: disk erişimini 'boşta' sınıfına al (ionice -c3); HDD'deki dosyalarda arayüzü yavaşlatmasın."""
    if not sys.platform.startswith("linux"):
        return
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        IOPRIO_WHO_PROCESS, IOPRIO_CLASS_IDLE = 1, 3
        libc.syscall(251 if os.uname().machine == "x86_64" else 30, IOPRIO_WHO_PROCESS, 0, IOPRIO_CLASS_IDLE << 13)
    except Exception:
        pass


def stop_worker():
    """Çalışan ısıtıcı varsa durdurur (arayüz ODA çalıştırmadan önce; ikisi aynı anda ODA çalıştırmasın). Durdurduysa True."""
    lock = _lock_path()
    try:
        pid = int(lock.read_text().strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid():
        return False
    try:
        if sys.platform.startswith("linux"):
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
            if b"--warm" not in cmd:                # kilit eski; pid başka bir sürece geçmiş
                return False
        import signal
        os.kill(pid, signal.SIGTERM)
    except (OSError, AttributeError):
        return False
    for _ in range(40):                              # en çok ~2 sn: işçi ODA'yı öldürüp kilidi bıraksın
        if not lock.exists():
            break
        time.sleep(0.05)
    return True


def spawn(paths):
    """Ayrı, bağlantısız bir süreç başlatır; arayüzü hiç bekletmez."""
    paths = [str(p) for p in paths if Path(p).suffix.lower() in (".dwg", ".dxf")]
    if not paths:
        return False
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, "--warm", *paths]
    else:
        cmd = [sys.executable, "-m", "cadapp", "--warm", *paths]
    kw = {}
    if sys.platform.startswith("win"):
        kw["creationflags"] = 0x08000000 | 0x00000200      # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         cwd=str(Path(__file__).resolve().parent.parent), **kw)
        return True
    except OSError:
        return False
