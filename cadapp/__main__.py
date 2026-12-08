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
    if len(sys.argv) > 1 and sys.argv[1] == "--warm":      # arka plan önbellek ısıtıcısı: arayüzsüz
        from .warmup import run_worker
        sys.exit(run_worker(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] in ("--convert", "--script"):     # arayüzsüz dönüştürme / komut dosyası
        from .cli import run
        sys.exit(run(sys.argv[1:]))
    args = [a for a in sys.argv[1:] if a != "--selftest"]
    test = "--selftest" in sys.argv[1:]
    sys.argv = [sys.argv[0]] + args
    app = QApplication(sys.argv)
    from .feedback import install_excepthook
    install_excepthook()                                # hatalar geri bildirime eklenebilsin
    app.setApplicationName("AnarcoCAD")
    files = [str(Path(a).resolve()) for a in sys.argv[1:] if not a.startswith("-") and Path(a).is_file()]
    server = None
    if not test:
        from . import instance
        if instance.send_to_running(files):             # zaten çalışıyor: dosyaları ona gönder, kapan
            sys.exit(0)
        server = instance.InstanceServer()
    app.setDesktopFileName("anarcocad")        # KDE/Wayland: görev çubuğu simgesi için .desktop ile eşleşir
    app.setWindowIcon(QIcon(str(data_dir() / "anarcocad.png")))
    w = MainWindow()
    w.show()
    if test:
        sys.exit(selftest(w, app, sys.argv[1] if len(sys.argv) > 1 else None))
    server.received.connect(w.handle_remote)
    for f in files:
        w.open_path(f)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
