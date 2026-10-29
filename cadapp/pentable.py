"""Kalem tablosu (CTB benzeri): AutoCAD renk numarasına (ACI) göre baskı rengi ve kalınlığı."""
import json
from pathlib import Path

from ezdxf.colors import DXF_DEFAULT_COLORS, int2rgb

from .paths import config_dir

PEN_DIR = config_dir() / "pens"
_REV = {}
for _i in range(255, 0, -1):
    _REV[int2rgb(DXF_DEFAULT_COLORS[_i])[:3]] = _i
for _k in ((0, 0, 0), (255, 255, 255)):
    _REV[_k] = 7                      # beyaz zeminde siyah/beyaz aynı kalemdir


def aci_of(qcolor):
    return _REV.get((qcolor.red(), qcolor.green(), qcolor.blue()))


def aci_hex(aci):
    r, g, b = int2rgb(DXF_DEFAULT_COLORS[aci])[:3]
    return f"#{r:02x}{g:02x}{b:02x}"


class PenTable:
    """entries: {aci: (renk '#rrggbb' ya da None=nesnenin rengi, kalınlık mm ya da None=nesnenin kalınlığı)}; default aynı biçimde (tabloda olmayan renkler)."""

    def __init__(self, name="Tablo", entries=None, default=(None, None)):
        self.name = name
        self.entries = dict(entries or {})
        self.default = tuple(default)

    def get(self, aci):
        return self.entries.get(aci, self.default)

    def to_json(self):
        return {"name": self.name, "default": list(self.default),
                "entries": {str(k): list(v) for k, v in self.entries.items()}}

    @classmethod
    def from_json(cls, d):
        return cls(d.get("name", "Tablo"), {int(k): tuple(v) for k, v in d.get("entries", {}).items()}, d.get("default", (None, None)))

    def save(self, path=None):
        PEN_DIR.mkdir(parents=True, exist_ok=True)
        path = Path(path) if path else PEN_DIR / (self.name + ".json")
        path.write_text(json.dumps(self.to_json(), ensure_ascii=False, indent=1), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path):
        if str(path).lower().endswith(".ctb"):
            return load_ctb(path)
        return cls.from_json(json.loads(Path(path).read_text(encoding="utf-8")))


def presets():
    black = "#000000"
    mono = PenTable("Siyah (tüm renkler)", default=(black, None))
    gray = PenTable("Gri tonlu", {i: ("#%02x%02x%02x" % ((v,) * 3), None) for i, v in
                                  ((1, 70), (2, 90), (3, 60), (4, 60), (5, 40), (6, 70), (7, 0), (8, 128), (9, 160))}, (black, None))
    pen = PenTable("Siyah + renge göre kalınlık", {1: (black, 0.50), 2: (black, 0.25), 3: (black, 0.35), 4: (black, 0.18),
                                                   5: (black, 0.70), 6: (black, 0.30), 7: (black, 0.35), 8: (black, 0.13), 9: (black, 0.13)},
                   (black, 0.25))
    return [mono, gray, pen]


def available():
    """Hazır tablolar + kullanıcının kaydettikleri."""
    out = presets()
    if PEN_DIR.is_dir():
        for p in sorted(PEN_DIR.glob("*.json")):
            try:
                out.append(PenTable.load(p))
            except Exception:
                pass
    return out


# ---- AutoCAD .ctb (renge bağlı çizim stili tablosu) ----
def _ctb_text(data):
    """Dosya zlib ile sıkıştırılmış ('pmzlibcodec' başlığı + sayaçlar + zlib akışı) ya da düz metindir."""
    import zlib
    mark = data.find(b"pmzlibcodec")
    if mark >= 0:
        start = mark + len(b"pmzlibcodec")
        for off in range(start, min(start + 40, len(data))):      # başlıktaki sayaçların uzunluğuna bağlı kalmadan akışı bul
            try:
                out = zlib.decompressobj().decompress(data[off:])
            except zlib.error:
                continue
            if b"plot_style" in out:
                return out.decode("latin-1")
        raise ValueError("CTB sıkıştırılmış verisi okunamadı")
    text = data.decode("latin-1")
    if "plot_style" not in text:
        raise ValueError("CTB dosyası değil")
    return text


def load_ctb(path):
    """.ctb → PenTable: stil i, ACI i+1'e karşılık gelir; renk=-1 (0xC3FFFFFF) nesne rengi, kalınlık 0 nesne kalınlığı demektir."""
    data = Path(path).read_bytes()
    text = _ctb_text(data)
    lines = text.splitlines()
    lw_table, styles = {}, {}
    mode, cur, idx = None, None, None
    for raw in lines:
        t = raw.strip()
        if t in ("custom_lineweight_table{", "lineweight_table{"):
            mode = "lw"; continue
        if t == "plot_style{":
            mode = "ps"; continue
        if t == "aci_table{":
            mode = "aci"; continue
        if mode == "lw":
            if t == "}":
                mode = None
            elif "=" in t:
                k, v = t.split("=", 1)
                try:
                    lw_table[int(k)] = float(v)
                except ValueError:
                    pass
        elif mode == "ps":
            if t.endswith("{") and t[:-1].strip().isdigit():
                idx, cur = int(t[:-1]), {}
            elif t == "}":
                if cur is not None:
                    styles[idx] = cur
                    cur = None
                else:
                    mode = None
            elif cur is not None and "=" in t:
                k, v = t.split("=", 1)
                cur[k.strip()] = v.strip().strip('"')
        elif mode == "aci" and t == "}":
            mode = None
    entries = {}
    for i, st in styles.items():
        aci = i + 1
        if not 1 <= aci <= 255:
            continue
        col = None
        try:
            c = int(st.get("color", "-1")) & 0xFFFFFFFF
            if (c >> 24) == 0xC2:
                col = "#%02x%02x%02x" % ((c >> 16) & 255, (c >> 8) & 255, c & 255)
        except ValueError:
            pass
        lw = lw_table.get(int(st.get("lineweight", "0") or 0)) or None
        if col is not None or lw:
            entries[aci] = (col, lw)
    return PenTable(Path(path).stem, entries)
