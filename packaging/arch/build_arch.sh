#!/bin/sh
# Arch paketi (.pkg.tar.zst): bağımlılıklar PyInstaller ile gömülür, /opt/anarcocad altına kurulur. Kök kullanıcıyla çalıştırmayın.
# Gereken: python3 + packaging/requirements-build.txt, makepkg.
# DIST=<klasör> verilirse hazır PyInstaller çıktısı (anarcocad/ klasörü) kullanılır (CI, linux işinin çıktısını yeniden paketler).
# makepkg bağımlılık denetimini atlamak için: NODEPS=1
set -eu
cd "$(dirname "$0")/../.."
VER=$(python3 -c "import cadapp; print(cadapp.__version__)")
W=build/arch; rm -rf "$W"; mkdir -p "$W"
if [ -z "${DIST:-}" ]; then
  python3 -m PyInstaller --noconfirm --workpath "$W/work" --distpath "$W/pyi" packaging/anarcocad.spec
  DIST="$W/pyi/anarcocad"
fi
STAGE="$W/stage/anarcocad-$VER"; mkdir -p "$STAGE/dist"
cp -a "$DIST/." "$STAGE/dist/"
cp LICENSE packaging/anarcocad.desktop cadapp/data/anarcocad.png "$STAGE/"
tar -C "$W/stage" -czf "$W/anarcocad-$VER-bundle.tar.gz" "anarcocad-$VER"
sed "s/^pkgver=.*/pkgver=$VER/" packaging/arch/PKGBUILD > "$W/PKGBUILD"
cd "$W"
makepkg -f ${NODEPS:+-d}
ls -la *.pkg.tar.*
