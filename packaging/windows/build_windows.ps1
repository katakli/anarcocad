# Windows kurucusu: PyInstaller + Inno Setup. Gereken: Python 3.10+, packaging\requirements-build.txt, Inno Setup 6 (iscc).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\..")
$ver = python -c "import cadapp; print(cadapp.__version__)"
python -m PyInstaller --noconfirm --workpath build\work --distpath build\dist packaging\anarcocad.spec
iscc "/DAppVersion=$ver" packaging\windows\installer.iss
Get-ChildItem build\*.exe
