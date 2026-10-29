# AnarcoCAD

Python + Qt (PySide6) + ezdxf ile yazılmış 2B CAD. DWG/DXF açar, çizer, düzenler, ölçülendirir, düzen (paper space) ve PDF/yazıcı çıktısı verir.

* BFK Medya ürünüdür. Hazırlayan: Kayin Atakli — https://github.com/katakli/anarcocad
* Lisans: GPL-3.0-or-later (`LICENSE`).
* **DWG desteği** için Open Design Alliance'ın ücretsiz *ODA File Converter* programı gerekir. Lisansı gereği AnarcoCAD ile birlikte
  verilmez; kendiniz kurun, uygulama otomatik tanır (Dosya → DWG desteği). DXF dosyaları ODA olmadan çalışır.
* Kaynaktan çalıştırma: `pip install -r requirements.txt && python -m cadapp [dosya]`.
* Paketler (deb, rpm, Arch, Windows): `packaging/` ve `.github/workflows/release.yml`.
