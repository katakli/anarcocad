"""Komut dosyaları (.scr): satır satır komut satırına yazılır; boş satır = Enter; ';' ile başlayan satır yorum.
Komut satırından SCRIPT, ya da arayüzsüz: python -m cadapp --script dosya.scr [cizim.dxf] [-o cikti.dxf]"""
from pathlib import Path


def read_lines(path):
    out = []
    for raw in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.rstrip("\r\n")
        if line.lstrip().startswith(";"):
            continue
        out.append(line.strip())
    return out


def run_lines(window, lines, max_steps=100000):
    """Satırları sırayla pencerenin komut satırına yazar; çalıştırılan satır sayısını döndürür."""
    n = 0
    for line in lines[:max_steps]:
        window._submitted(line)
        n += 1
    window.editor.end_tool()
    return n
