"""Komut kısayolları (takma adlar): kullanıcı düzenleyebilir, ~/.config/cadapp/aliases.json içinde saklanır."""
import json
import re
from collections import defaultdict
from pathlib import Path

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .editor import ALIASES, norm_cmd

from .paths import config_dir

PATH = config_dir() / "aliases.json"
DEFAULTS = dict(ALIASES)            # yerleşik kısayollar (kullanıcı ayarı uygulanmadan önceki hâl)

NAMES = {
    "line": "Çizgi", "pline": "Polilin", "rect": "Dikdörtgen", "circle": "Daire", "arc": "Yay", "polygon": "Çokgen", "spline": "Spline", "viewport": "Düzen penceresi ekle", "vpscale": "Pencere ölçeği", "xline": "Yardımcı doğru (XLINE)", "ray": "Işın (RAY)", "leader": "Leader (ok + yazı)",
    "ellipse": "Elips", "point": "Nokta", "hatch": "Tarama", "text": "Yazı (tek satır)", "mtext": "Çok satırlı yazı",
    "attdef": "Blok niteliği tanımla", "attsync": "Nitelikleri blokla eşitle", "move": "Taşı", "copy": "Kopyala", "rotate": "Döndür", "scale": "Ölçekle",
    "mirror": "Aynala", "offset": "Ötele", "trim": "Kırp", "extend": "Uzat", "explode": "Parçala", "stretch": "Gerdir",
    "fillet": "Köşe yuvarla", "chamfer": "Pah", "array": "Dizi", "break": "Kopar", "join": "Birleştir",
    "matchprop": "Özellik aktar", "erase": "Sil", "block": "Blok oluştur", "insert": "Blok ekle",
    "dim": "Ölçü (lineer)", "dimaligned": "Hizalı ölçü", "dimradius": "Yarıçap ölçüsü", "dimdiameter": "Çap ölçüsü",
    "dimangular": "Açı ölçüsü", "dimbaseline": "Taban ölçü", "dimstyle": "Ölçü ayarları", "textstyle": "Yazı stilleri",
    "linetypes": "Çizgi tipleri", "textedit": "Yazı / nitelik düzenle", "print": "Yazdır", "undo": "Geri al",
    "redo": "Yinele", "options": "Seçenekler", "dist": "Mesafe", "area": "Alan", "list": "Nesne bilgisi (liste)", "id": "Koordinat", "zoomwin": "Pencere yakınlaştır", "zoomprev": "Önceki görünüm", "osnap": "Nesne yakalama", "ortho": "Ortho", "pan": "Kaydır", "fit": "Sığdır (zoom)",
}
_VALID = re.compile(r"^[A-Z0-9_]+$")


def _by_command(mapping):
    out = defaultdict(list)
    for a, c in mapping.items():
        out[c].append(a)
    return out


def load():
    """Kayıtlı kısayolları ALIASES'e uygular (açılışta bir kez)."""
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
    except Exception:
        return
    apply({c: v for c, v in data.items() if c in set(DEFAULTS.values())})


def apply(custom):
    """custom: {komut: [kısayollar]}; listede olmayan komutlar yerleşik hâlinde kalır."""
    for cmd, names in custom.items():
        for a in [a for a, c in ALIASES.items() if c == cmd]:
            del ALIASES[a]
        for n in names:
            ALIASES[norm_cmd(n)] = cmd


def current():
    return _by_command(ALIASES)


def save():
    """Yerleşikten farklı olan komutları dosyaya yazar."""
    default, cur = _by_command(DEFAULTS), current()
    diff = {c: sorted(cur.get(c, [])) for c in default if sorted(cur.get(c, [])) != sorted(default[c])}
    PATH.parent.mkdir(parents=True, exist_ok=True)
    if diff:
        PATH.write_text(json.dumps(diff, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        PATH.unlink(missing_ok=True)


class AliasDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Komut kısayolları")
        self.resize(560, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Her komut için kısayolları virgülle ayırarak yazın (harf/rakam, büyük-küçük fark etmez). Aynı kısayol iki komutta olamaz."))
        cmds = sorted(set(DEFAULTS.values()), key=lambda c: NAMES.get(c, c).lower())
        self.cmds = cmds
        self.table = QTableWidget(len(cmds), 2)
        self.table.setHorizontalHeaderLabels(["Komut", "Kısayollar"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        cur = current()
        self.edits = []
        for r, c in enumerate(cmds):
            item = QTableWidgetItem(NAMES.get(c, c))
            item.setFlags(item.flags() & ~item.flags().ItemIsEditable)
            self.table.setItem(r, 0, item)
            e = QLineEdit(", ".join(sorted(cur.get(c, []), key=lambda a: (len(a), a))))
            self.table.setCellWidget(r, 1, e)
            self.edits.append(e)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        reset = QPushButton("Hepsini varsayılana döndür")
        reset.clicked.connect(self._reset)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        row.addWidget(reset)
        row.addStretch(1)
        row.addWidget(bb)
        lay.addLayout(row)

    def _reset(self):
        d = _by_command(DEFAULTS)
        for c, e in zip(self.cmds, self.edits):
            e.setText(", ".join(sorted(d.get(c, []), key=lambda a: (len(a), a))))

    def collect(self):
        """{komut: [kısayol…]} ya da hata iletisi (str)."""
        seen, out = {}, {}
        for c, e in zip(self.cmds, self.edits):
            names = []
            for raw in e.text().split(","):
                n = norm_cmd(raw)
                if not n:
                    continue
                if not _VALID.match(n):
                    return f"“{raw.strip()}” geçersiz: yalnız harf, rakam ve alt çizgi kullanın."
                if n in seen and seen[n] != c:
                    return f"“{n}” hem “{NAMES.get(seen[n], seen[n])}” hem “{NAMES.get(c, c)}” için yazılmış."
                seen[n] = c
                if n not in names:
                    names.append(n)
            if not names:
                return f"“{NAMES.get(c, c)}” için en az bir kısayol gerekli."
            out[c] = names
        return out

    def accept(self):
        res = self.collect()
        if isinstance(res, str):
            QMessageBox.warning(self, "Kısayollar", res)
            return
        apply(res)
        save()
        super().accept()
