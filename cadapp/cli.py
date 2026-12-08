"""Arayüzsüz kullanım: dönüştürme ve komut dosyası çalıştırma (Qt 'offscreen' ile)."""
import os
import sys
from pathlib import Path


def _usage():
    print("Kullanım:\n  python -m cadapp --convert GİRDİ ÇIKTI [--size PİKSEL]    (ÇIKTI: .svg .png .dxf .dwg)\n"
          "  python -m cadapp --script DOSYA.scr [GİRDİ] [-o ÇIKTI]      (komutları çalıştırır; ÇIKTI verilirse kaydeder)")
    return 2


def run(argv):
    """argv: --convert / --script ile başlayan argüman listesi. Çıkış kodu döner."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(["anarcocad"])
    from .document import CadDocument
    from .main_window import MainWindow
    if argv[0] == "--convert":
        if len(argv) < 3:
            return _usage()
        src, dst = Path(argv[1]), Path(argv[2])
        size = int(argv[argv.index("--size") + 1]) if "--size" in argv else 2400
        w = MainWindow()
        w.load(CadDocument.open(src))
        return _save(w, dst, size)
    if argv[0] == "--script":
        if len(argv) < 2:
            return _usage()
        from .script import read_lines, run_lines
        rest = argv[2:]
        out = None
        if "-o" in rest:
            i = rest.index("-o")
            out = Path(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        w = MainWindow()
        if rest:
            w.load(CadDocument.open(Path(rest[0])))
        n = run_lines(w, read_lines(argv[1]))
        print(f"{n} satır çalıştırıldı.", flush=True)
        return _save(w, out) if out else 0
    return _usage()


def _save(w, dst, size=2400):
    ext = dst.suffix.lower()
    if ext in (".svg", ".png"):
        from .exportimg import export_image
        r = export_image(w.editor, str(dst), longest=size)
        if r is None:
            print("Çizim boş; dışa aktarılacak bir şey yok.", file=sys.stderr)
            return 1
        print(f"Yazıldı: {dst} ({r[0]}×{r[1]})", flush=True)
        return 0
    if ext == ".dxf":
        w.cad.save_dxf(dst)
        print(f"Yazıldı: {dst}", flush=True)
        return 0
    if ext == ".dwg":
        tmp, dwg, problems = w.cad.prepare_dwg()
        try:
            w.cad.commit_dwg(dwg, dst)
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
        print(f"Yazıldı: {dst}" + (f" (uyarı: {len(problems)} sorun)" if problems else ""), flush=True)
        return 0
    print(f"Desteklenmeyen çıktı türü: {ext}", file=sys.stderr)
    return 2
