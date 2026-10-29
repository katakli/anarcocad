# PyInstaller (onedir): hem Linux hem Windows için ortak. Çalıştırma: pyinstaller packaging/anarcocad.spec
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = collect_submodules("ezdxf.addons.drawing") + collect_submodules("shapely")
datas = collect_data_files("ezdxf") + [("../cadapp/data", "cadapp/data")]

a = Analysis(
    ["entry.py"],
    pathex=[".."],
    datas=datas,
    hiddenimports=hidden,
    excludes=["matplotlib", "tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="anarcocad", console=False, icon="../cadapp/data/anarcocad.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="anarcocad")
