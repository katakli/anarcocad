import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow
from .paths import data_dir


def selftest(w, app, path):
    """Paket sınaması (--selftest [dosya.dxf]): pencereyi kurar, dosyayı açıp çizer, çıkış kodu 0 ile biter."""
    from . import __version__
    if path:
        w.open_path(path)
    app.processEvents()
    w.view.grab()
    n = len(list(w.cad.msp))
    if sys.stdout is not None:                    # Windows'ta konsolsuz (windowed) exe'de stdout yoktur
        print(f"AnarcoCAD {__version__} selftest ok: {n} nesne", flush=True)
    return 0


def main():
    args = [a for a in sys.argv[1:] if a != "--selftest"]
    test = "--selftest" in sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    app = QApplication(sys.argv)
    app.setApplicationName("AnarcoCAD")
    app.setDesktopFileName("anarcocad")        # KDE/Wayland: görev çubuğu simgesi için .desktop ile eşleşir
    app.setWindowIcon(QIcon(str(data_dir() / "anarcocad.png")))
    w = MainWindow()
    w.show()
    if test:
        sys.exit(selftest(w, app, sys.argv[1] if len(sys.argv) > 1 else None))
    if len(sys.argv) > 1:
        w.open_path(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
