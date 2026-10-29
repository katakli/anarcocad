#!/bin/sh
# Linux paketleri (deb, rpm, tar.gz): bağımlılıklar PyInstaller ile pakete gömülür, /opt/anarcocad altına kurulur.
# Gereken: python3 + packaging/requirements-build.txt, fpm (gem install fpm), rpm (rpm paketi), tar.
# Glibc uyumu için bu betik eski bir dağıtımda (örn. Ubuntu 22.04) çalıştırılmalıdır; CI bunu yapar.
set -eu
cd "$(dirname "$0")/../.."
VER=$(python3 -c "import cadapp; print(cadapp.__version__)")
MAINTAINER=${MAINTAINER:-"Kayin Atakli <katakli@users.noreply.github.com>"}
URL=${URL:-"https://github.com/katakli/anarcocad"}
OUT=build/linux; ROOT=$OUT/pkgroot
rm -rf "$OUT"; mkdir -p "$OUT"

python3 -m PyInstaller --noconfirm --workpath "$OUT/work" --distpath "$OUT/dist" packaging/anarcocad.spec

mkdir -p "$ROOT/opt/anarcocad" "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/doc/anarcocad"
cp -a "$OUT/dist/anarcocad/." "$ROOT/opt/anarcocad/"
ln -s /opt/anarcocad/anarcocad "$ROOT/usr/bin/anarcocad"
cp packaging/anarcocad.desktop "$ROOT/usr/share/applications/anarcocad.desktop"
{ echo "AnarcoCAD — BFK Medya ürünüdür."; echo "Copyright (C) 2026 BFK Medya"; echo "Hazırlayan / maintained by: Kayin Atakli <katakli@users.noreply.github.com>"; echo "https://github.com/katakli/anarcocad"; echo; cat LICENSE; } > "$ROOT/usr/share/doc/anarcocad/copyright"
python3 - "$ROOT" <<'PY'
import sys
from pathlib import Path
from PIL import Image
root = Path(sys.argv[1])
im = Image.open("cadapp/data/anarcocad.png").convert("RGBA")
for s in (512, 256, 128, 64, 48, 32):
    d = root / "usr/share/icons/hicolor" / f"{s}x{s}" / "apps"
    d.mkdir(parents=True, exist_ok=True)
    im.resize((s, s), Image.LANCZOS).save(d / "anarcocad.png")
PY
chmod 755 "$ROOT/opt/anarcocad/anarcocad"

DESC="BFK Medya ürünüdür. 2B CAD: DWG/DXF çizimleri aç, çiz, düzenle, ölçülendir, yazdır. DWG için ODA File Converter ayrıca kurulmalıdır (pakete dahil değildir)."
pack() {   # pack <tür> <dosya> <kategori> <bağımlılıklar…>
  type=$1; file=$2; cat=$3; shift 3
  deps=""; for d in "$@"; do deps="$deps -d $d"; done
  # shellcheck disable=SC2086
  fpm -s dir -n anarcocad -v "$VER" --license GPL-3.0-or-later --maintainer "$MAINTAINER" --vendor "BFK Medya" --url "$URL" \
      --architecture x86_64 -C "$ROOT" --description "$DESC" -t "$type" -p "$file" --category "$cat" $deps .
}
# Qt'nin xcb eklentisinin istediği sistem kütüphaneleri
pack deb "$OUT/anarcocad_${VER}_amd64.deb" graphics libxcb-cursor0 libgl1 libegl1 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3
pack rpm "$OUT/anarcocad-${VER}-1.x86_64.rpm" Applications/Engineering xcb-util-cursor mesa-libGL mesa-libEGL libxkbcommon-x11 fontconfig dbus-libs
tar -C "$OUT/dist" -czf "$OUT/anarcocad-${VER}-linux-x86_64.tar.gz" anarcocad
ls -la "$OUT"/*.deb "$OUT"/*.rpm "$OUT"/*.tar.gz
