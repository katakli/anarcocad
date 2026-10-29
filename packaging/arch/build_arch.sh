#!/bin/sh
# Arch paketi (.pkg.tar.zst): kaynak arşivini hazırlar ve makepkg çalıştırır. Kök kullanıcıyla çalıştırmayın.
# Sistem bağımlılıkları kurulu değilse: NODEPS=1 ./packaging/arch/build_arch.sh  (yalnız paketlemek için, çalıştırmak için kurulu olmalı)
set -eu
cd "$(dirname "$0")/../.."
VER=$(python3 -c "import cadapp; print(cadapp.__version__)")
W=build/arch; rm -rf "$W"; mkdir -p "$W"
STAGE="$W/stage/anarcocad-$VER"; mkdir -p "$STAGE/packaging"
cp -r cadapp LICENSE README.md pyproject.toml "$STAGE/"
cp packaging/anarcocad.desktop "$STAGE/packaging/"
find "$STAGE" -name __pycache__ -prune -exec rm -rf {} +
tar -C "$W/stage" -czf "$W/anarcocad-$VER.tar.gz" "anarcocad-$VER"
sed "s/^pkgver=.*/pkgver=$VER/" packaging/arch/PKGBUILD > "$W/PKGBUILD"
cd "$W"
makepkg -f ${NODEPS:+-d} ${SKIPPGP:+--skippgpcheck}
ls -la *.pkg.tar.*
