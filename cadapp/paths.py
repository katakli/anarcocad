"""Platforma göre kullanıcı klasörleri. Linux'ta eski konumlar (~/.config/cadapp, ~/.cache/cadapp) korunur."""
import os
import sys
from pathlib import Path

WINDOWS = sys.platform.startswith("win")
MAC = sys.platform == "darwin"


def config_dir():
    if WINDOWS:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "AnarcoCAD"
    if MAC:
        return Path.home() / "Library" / "Application Support" / "AnarcoCAD"
    return Path.home() / ".config" / "cadapp"


def cache_dir():
    if WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "AnarcoCAD" / "Cache" / "docs"
    if MAC:
        return Path.home() / "Library" / "Caches" / "AnarcoCAD" / "docs"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "cadapp" / "docs"


def data_dir():
    """Paketle gelen sabit dosyalar (simge): kaynaktan çalışırken cadapp/data, PyInstaller paketinde de aynı göreli yol."""
    return Path(__file__).resolve().parent / "data"
