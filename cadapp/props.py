"""Nesne özellikleri: renk, çizgi tipi, çizgi kalınlığı (KATMANDAN / BLOKTAN / açık değer)."""
from ezdxf.colors import DXF_DEFAULT_COLORS, int2rgb, rgb2int
from ezdxf.tools import standards

BYLAYER_COLOR = ("aci", 256)
BYBLOCK_COLOR = ("aci", 0)
BASIC_COLORS = [(1, "Kırmızı"), (2, "Sarı"), (3, "Yeşil"), (4, "Camgöbeği"), (5, "Mavi"), (6, "Eflatun"), (7, "Beyaz/Siyah")]
LINEWEIGHTS = [0, 5, 9, 13, 15, 18, 20, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100, 106, 120, 140, 158, 200, 211]   # 1/100 mm
LW_BYLAYER, LW_BYBLOCK, LW_DEFAULT = -1, -2, -3
BYLAYER, BYBLOCK = "BYLAYER", "BYBLOCK"


def aci_rgb(n):
    return tuple(int2rgb(DXF_DEFAULT_COLORS[n if 0 < n < 256 else 7]))


def color_text(spec):
    kind, v = spec
    if kind == "rgb":
        r, g, b = int2rgb(v)
        return f"RGB {r},{g},{b}"
    if v == 256:
        return "KATMANDAN"
    if v == 0:
        return "BLOKTAN"
    return dict(BASIC_COLORS).get(v, f"Renk {v}")


def color_rgb(spec, layer_spec=None):
    kind, v = spec
    if kind == "rgb":
        return tuple(int2rgb(v))
    return aci_rgb(v) if 0 < v < 256 else (128, 128, 128)


def lw_text(v):
    return {LW_BYLAYER: "KATMANDAN", LW_BYBLOCK: "BLOKTAN", LW_DEFAULT: "VARSAYILAN"}.get(v, f"{v / 100:.2f} mm")


def entity_color(e):
    d = e.dxf
    if d.hasattr("true_color"):
        return ("rgb", d.true_color)
    return ("aci", d.get("color", 256))


def entity_linetype(e):
    lt = e.dxf.get("linetype", BYLAYER)
    return lt.upper() if lt.upper() in (BYLAYER, BYBLOCK) else lt


def entity_lineweight(e):
    return e.dxf.get("lineweight", LW_BYLAYER)


def set_color(ns, spec):
    """DXF öznitelik uzayına (nesne ya da katman) renk yazar."""
    kind, v = spec
    if kind == "rgb":
        ns.true_color = v
    else:
        ns.discard("true_color")
        ns.color = v


def layer_color(layer):
    return entity_color(layer)


def ensure_linetype(doc, name):
    """name belgede yoksa ezdxf standart kütüphanesinden ekler; yoksa False."""
    if name.upper() in (BYLAYER, BYBLOCK) or name in doc.linetypes:
        return True
    for n, desc, pattern in library():
        if n.upper() == name.upper():
            doc.linetypes.add(n, pattern=pattern, description=desc)
            return True
    return False


EXTRA_LINETYPES = [        # ezdxf kütüphanesinde olmayan, AutoCAD'de yaygın tipler (DASHED ile aynı ölçek mantığı)
    ("HIDDEN", "Hidden __ __ __ __ __ __ __ __ __ __ __ __ __ __ __", [0.35, 0.25, -0.1]),
    ("HIDDENX2", "Hidden (2x) ____  ____  ____  ____  ____  ____", [0.7, 0.5, -0.2]),
    ("HIDDEN2", "Hidden (.5x) _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _", [0.175, 0.125, -0.05]),
]


# AutoCAD acadiso.lin desenleri (mm): LTSCALE=1'de 12,7 mm çizgi / 6,35 mm boşluk. ezdxf'in kendi desenleri (boşluk 1/5) bunun yerine geçmez.
_ISO = {"DASHED": [12.7, -6.35], "DASHED2": [6.35, -3.175], "DASHEDX2": [25.4, -12.7],
        "HIDDEN": [6.35, -3.175], "HIDDEN2": [3.175, -1.5875], "HIDDENX2": [12.7, -6.35],
        "CENTER": [31.75, -6.35, 6.35, -6.35], "CENTER2": [19.05, -3.175, 3.175, -3.175], "CENTERX2": [63.5, -12.7, 12.7, -12.7],
        "DASHDOT": [12.7, -6.35, 0, -6.35], "DASHDOT2": [6.35, -3.175, 0, -3.175], "DASHDOTX2": [25.4, -12.7, 0, -12.7],
        "DOT": [0, -6.35], "DOT2": [0, -3.175], "DOTX2": [0, -12.7],
        "PHANTOM": [31.75, -6.35, 6.35, -6.35, 6.35, -6.35], "PHANTOM2": [15.875, -3.175, 3.175, -3.175, 3.175, -3.175],
        "PHANTOMX2": [63.5, -12.7, 12.7, -12.7, 12.7, -12.7],
        "DIVIDE": [12.7, -6.35, 0, -6.35, 0, -6.35], "DIVIDE2": [6.35, -3.175, 0, -3.175, 0, -3.175], "DIVIDEX2": [25.4, -12.7, 0, -12.7, 0, -12.7]}


def library():
    """Standart çizgi tipi kütüphanesi: [(ad, açıklama, desen)]. Desen: [toplam, +çizgi, −boşluk, …]."""
    out = []
    for n, desc, pat in list(standards.linetypes()) + EXTRA_LINETYPES:
        iso = _ISO.get(n.upper())
        if iso:
            pat = [sum(abs(v) for v in iso)] + iso
        out.append((n, desc, pat))
    return out


def attribs(ed):
    """Yeni nesneler için geçerli katman + özellikler."""
    a = {"layer": ed.layer}
    kind, v = ed.cur_color
    if (kind, v) != BYLAYER_COLOR:
        if kind == "rgb":
            a["true_color"] = v
        else:
            a["color"] = v
    if ed.cur_linetype != BYLAYER:
        if ensure_linetype(ed.cad.doc, ed.cur_linetype):
            a["linetype"] = ed.cur_linetype
    if ed.cur_lineweight != LW_BYLAYER:
        a["lineweight"] = ed.cur_lineweight
    if abs(ed.cur_ltscale - 1.0) > 1e-9:
        a["ltscale"] = ed.cur_ltscale
    return a


def apply_to(e, color=None, linetype=None, lineweight=None, ltscale=None, layer=None):
    """e'nin kopyasını verilen özelliklerle döndürür (None olanlar değişmez)."""
    n = e.copy()
    if color is not None:
        set_color(n.dxf, color)
    if linetype is not None and ensure_linetype(e.doc, linetype):
        n.dxf.linetype = linetype
    if lineweight is not None:
        n.dxf.lineweight = lineweight
    if ltscale is not None:
        n.dxf.ltscale = ltscale
    if layer is not None:
        n.dxf.layer = layer
    return n
