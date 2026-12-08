"""Ölçülendirme: ayarlar, stil, araçlar (lineer/hizalı zincirli, yarıçap, çap, açı)."""
import math

from . import tools
from .tools import Tool

STYLE = "CAD_OLCU"
UNIT_FACTOR = {"mm": 1.0, "cm": 0.1, "m": 0.001}          # kâğıttaki mm -> çizim birimi
INSUNITS = {4: "mm", 5: "cm", 6: "m"}
PAPER_TEXT_MM = 2.5                                        # kâğıtta yazı yüksekliği
PAPER_BASE_GAP_MM = 7.0                                    # kâğıtta taban ölçü çizgileri arası


# Uç tipleri: (DXF blok adı, görünen ad). "" = kapalı dolu ok (AutoCAD varsayılanı).
ARROWS = [("ARCHTICK", "Eğik çizgi (mimari)"), ("OBLIQUE", "Eğik çizgi (ince)"), ("", "Dolu ok"),
          ("CLOSEDBLANK", "Boş ok"), ("CLOSED", "Kapalı ok"), ("OPEN", "Açık ok"), ("OPEN30", "Açık ok 30°"),
          ("OPEN90", "Dik açı"), ("DOT", "Nokta"), ("DOTSMALL", "Küçük nokta"), ("DOTBLANK", "Boş daire"),
          ("SMALL", "Küçük boş daire"), ("ORIGIN", "Orijin işareti"), ("BOXFILLED", "Dolu kare"),
          ("BOXBLANK", "Boş kare"), ("INTEGRAL", "İntegral"), ("NONE", "Yok")]
TICKS = ("ARCHTICK", "OBLIQUE", "INTEGRAL", "NONE")         # ölçü çizgisini uzantı çizgisinin ötesine taşıyabilen uçlar
TEXT_POS = {"above": 1, "center": 0, "below": 4}             # DIMTAD
# kâğıtta mm cinsinden varsayılan boyutlar (ölçek × birim ile çizim birimine çevrilir)
PAPER = {"text_h": PAPER_TEXT_MM, "arrow_size": 2.5, "text_gap": 0.75, "ext_offset": 1.0, "ext_beyond": 2.0,
         "dim_extend": 0.0, "fixed_ext_len": 5.0, "base_gap": PAPER_BASE_GAP_MM}
# oturumlar arasında hatırlanan biçim seçimleri (uzunluklar ölçeğe bağlı olduğundan hatırlanmaz)
REMEMBERED = ("arrow", "text_pos", "text_align", "fixed_ext", "clr_dim", "clr_ext", "clr_text", "dsep", "suffix", "text_style")


class DimSettings:
    """Ölçü ayarları. style=None: 'Ayarlarım' (CAD_OLCU + aşağıdaki değerler); aksi halde dosyadaki stil aynen kullanılır.
    Uzunluklar çizim biriminde; resize() ölçek/birime göre varsayılanlara döndürür."""

    def __init__(self, doc):
        self.style = None
        self.scale = 50
        self.unit = INSUNITS.get(int(doc.header.get("$INSUNITS", 4) or 4), "mm")
        self.dec = 0
        self.lfac = 1.0
        self.arrow = "ARCHTICK"
        self.text_pos = "above"           # above / center / below
        self.text_align = "aligned"       # aligned (çizgiye paralel) / horizontal (hep yatay)
        self.fixed_ext = False            # sabit uzunluklu uzantı çizgisi
        self.clr_dim = self.clr_ext = self.clr_text = 256       # ACI; 256 = katmandan
        self.dsep = ","
        self.suffix = ""
        self.text_style = "Standard"
        self.load_prefs()
        self.resize()
        d = default_style(doc)                # dosyada varsayılan yapılmış stil varsa onunla başla
        if d:
            load_style(doc, d, self)

    # geriye uyum: eski kod ve testler tick=True/False kullanır
    @property
    def tick(self):
        return self.arrow in ("ARCHTICK", "OBLIQUE")

    @tick.setter
    def tick(self, on):
        self.arrow = "ARCHTICK" if on else ""

    def factor(self):
        return self.scale * UNIT_FACTOR[self.unit]

    def resize(self):
        """Tüm uzunlukları ölçek ve birime göre varsayılan kâğıt boyutlarından hesaplar."""
        k = self.factor()
        paper = dict(PAPER)
        try:                                  # "Varsayılan yap" ile kaydedilen kâğıt boyutları
            from PySide6.QtCore import QSettings
            st = QSettings("kayin", "cad")
            for name in PAPER:
                v = st.value("dim/paper/" + name)
                if v is not None:
                    paper[name] = float(v)
        except Exception:
            pass
        for name, mm in paper.items():
            setattr(self, name, mm * k)

    def save_paper_prefs(self):
        """Uzunlukları kâğıt mm'si olarak hatırlar: yeni çizimlerde ölçeğe göre aynı görünür."""
        try:
            from PySide6.QtCore import QSettings
            st = QSettings("kayin", "cad")
            k = self.factor() or 1.0
            for name in PAPER:
                st.setValue("dim/paper/" + name, float(getattr(self, name)) / k)
        except Exception:
            pass

    def default_text_h(self):
        return PAPER_TEXT_MM * self.factor()

    def default_base_gap(self):
        return PAPER_BASE_GAP_MM * self.factor()

    def load_prefs(self):
        try:
            from PySide6.QtCore import QSettings
            st = QSettings("kayin", "cad")
            for name in REMEMBERED:
                v = st.value("dim/" + name)
                if v is None:
                    continue
                cur = getattr(self, name)
                setattr(self, name, type(cur)(v) if not isinstance(cur, bool) else str(v).lower() in ("true", "1"))
        except Exception:
            pass

    def save_prefs(self):
        try:
            from PySide6.QtCore import QSettings
            st = QSettings("kayin", "cad")
            for name in REMEMBERED:
                st.setValue("dim/" + name, getattr(self, name))
        except Exception:
            pass


def override_of(s, doc=None):
    """'Ayarlarım' için ölçüye yazılacak stil geçersiz kılmaları (DIMSTYLE değişkenleri)."""
    ov = {"dimscale": 1, "dimtxt": s.text_h, "dimasz": s.arrow_size, "dimexe": s.ext_beyond, "dimexo": s.ext_offset,
          "dimgap": s.text_gap, "dimdec": s.dec, "dimlfac": s.lfac, "dimadec": 1, "dimblk": s.arrow, "dimsah": 0,
          "dimtad": TEXT_POS.get(s.text_pos, 1), "dimtih": int(s.text_align == "horizontal"),
          "dimtoh": int(s.text_align == "horizontal"), "dimdle": s.dim_extend if s.arrow in TICKS else 0.0,
          "dimfxlon": int(s.fixed_ext), "dimfxl": s.fixed_ext_len, "dimclrd": s.clr_dim, "dimclre": s.clr_ext,
          "dimclrt": s.clr_text, "dimdsep": 46 if s.dsep == "." else 44, "dimpost": f"<>{s.suffix}" if s.suffix else ""}
    if doc is None or s.text_style in doc.styles:
        ov["dimtxsty"] = s.text_style
    return ov


def ensure_style(doc):
    if STYLE not in doc.dimstyles:
        doc.dimstyles.new(STYLE, dxfattribs={
            "dimtxsty": "Standard", "dimtad": 1, "dimtih": 0, "dimtoh": 0, "dimzin": 0, "dimdsep": 44,   # 44 = virgül
            "dimlunit": 2, "dimscale": 1, "dimlfac": 1, "dimdec": 0, "dimtxt": 125, "dimasz": 125,
            "dimexe": 100, "dimexo": 50, "dimgap": 40, "dimadec": 1, "dimazin": 2})
    return STYLE


def _patch_dimpost_export():
    """ezdxf R2007+ DIMSTYLE kaydına DIMPOST/DIMAPOST (kod 3/4) yazmıyor; DXF başvurusunda geçerli: listeye ekle."""
    try:
        from ezdxf.entities import dimstyle as m
        if "dimpost" not in m.EXPORT_MAP_R2007:
            i = m.EXPORT_MAP_R2007.index("flags") + 1
            m.EXPORT_MAP_R2007[i:i] = ["dimpost", "dimapost"]
    except Exception:
        pass


_patch_dimpost_export()

DEFAULT_VAR = "ANARCOCAD_DIMSTYLE"            # dosyada varsayılan ölçü stili (özel üstbilgi değişkeni)
ARROW_NAMES = {n for n, _ in ARROWS}


def style_values(s, doc=None):
    """Ayarların adlı bir DIMSTYLE'a yazılacak tam değerleri."""
    v = override_of(s, doc)
    v.update(dimdli=s.base_gap, dimlunit=2, dimzin=0, dimazin=2, dimtsz=0)
    return v


def load_style(doc, name, s):
    """Dosyadaki stilin değerlerini s'ye okur (s.style = name) ve s'yi döndürür."""
    ds = doc.dimstyles.get(name)
    g = ds.dxf.get
    k = float(g("dimscale", 1) or 1)
    num = lambda key, d: float(g(key, d) if g(key, d) is not None else d)
    s.style = name
    s.text_h = num("dimtxt", 2.5) * k
    s.arrow_size = num("dimasz", 2.5) * k
    s.text_gap = abs(num("dimgap", 0.625)) * k
    s.ext_offset = num("dimexo", 0.625) * k
    s.ext_beyond = num("dimexe", 1.25) * k
    s.dim_extend = num("dimdle", 0) * k
    s.fixed_ext_len = num("dimfxl", 1) * k
    if num("dimdli", 0) > 0:
        s.base_gap = num("dimdli", 0) * k
    s.dec = int(g("dimdec", 4) or 0)
    s.lfac = num("dimlfac", 1) or 1.0
    if num("dimtsz", 0) > 0:
        s.arrow = "OBLIQUE"
    else:
        a = (g("dimblk1", "") if g("dimsah", 0) else g("dimblk", "")) or ""
        a = a.upper().lstrip("_")
        s.arrow = "" if a in ("CLOSEDFILLED",) else (a if a in ARROW_NAMES else "")
    s.text_pos = {0: "center", 4: "below"}.get(int(g("dimtad", 1) or 0), "above")
    s.text_align = "horizontal" if g("dimtih", 0) and g("dimtoh", 0) else "aligned"
    s.fixed_ext = bool(g("dimfxlon", 0))
    s.clr_dim, s.clr_ext, s.clr_text = int(g("dimclrd", 0)), int(g("dimclre", 0)), int(g("dimclrt", 0))
    s.dsep = "." if int(g("dimdsep", 44) or 44) == 46 else ","
    post = g("dimpost", "") or ""
    s.suffix = post.split("<>", 1)[1] if "<>" in post else post
    s.text_style = g("dimtxsty", "Standard") or "Standard"
    return s


def save_style(doc, name, s):
    """Ayarları adlı stile yazar (yoksa oluşturur). (stil, eski değerler ya da None) döndürür."""
    old = None
    if name in doc.dimstyles:
        ds = doc.dimstyles.get(name)
        old = ds.dxfattribs(drop={"handle", "owner"})
    else:
        ds = doc.dimstyles.new(name)
    v = style_values(s, doc)
    blk = v.pop("dimblk")
    txsty = v.pop("dimtxsty", None)
    for key, val in v.items():
        ds.dxf.set(key, val)
    ds.dxf.dimscale = 1
    ds.dxf.dimsah = 0
    ds.set_arrows(blk=blk)
    if txsty:
        ds.dxf.dimtxsty = txsty
    return ds, old


def restore_style(doc, name, attribs):
    """save_style'ın geri alınması: attribs None ise stil yeni oluşturulmuştu, silinir."""
    if attribs is None:
        if name in doc.dimstyles:
            doc.dimstyles.remove(name)
        return
    ds = doc.dimstyles.get(name) if name in doc.dimstyles else doc.dimstyles.new(name)
    for key in list(ds.dxfattribs(drop={"handle", "owner", "name"})):
        if key not in attribs:
            ds.dxf.discard(key)
    for key, val in attribs.items():
        if key != "name":
            try:
                ds.dxf.set(key, val)
            except Exception:
                pass


def default_style(doc):
    """Dosyada 'Varsayılan yap' ile seçilmiş stil (yoksa None)."""
    try:
        n = doc.header.custom_vars.get(DEFAULT_VAR)
    except Exception:
        return None
    return n if n and n in doc.dimstyles else None


def set_default_style(doc, name):
    """name=None: varsayılan 'Ayarlarım' olur. Dosyaya yazılır; AutoCAD için $DIMSTYLE de güncellenir."""
    cv = doc.header.custom_vars
    if cv.has_tag(DEFAULT_VAR):
        cv.remove(DEFAULT_VAR, all=True)
    if name:
        cv.append(DEFAULT_VAR, name)
        doc.header["$DIMSTYLE"] = name


def _same(a, b):
    if a.keys() != b.keys():
        return False
    for k in a:
        x, y = a[k], b[k]
        if isinstance(x, float) or isinstance(y, float):
            try:
                if abs(float(x) - float(y)) > 1e-3 * max(1.0, abs(float(x)), abs(float(y))):
                    return False
            except (TypeError, ValueError):
                return False
        elif x != y:
            return False
    return True


def style_override(s, doc):
    """(stil adı, geçersiz kılmalar): dosya stili değiştirilmeden kullanılıyorsa geçersiz kılma yok."""
    if s.style and s.style in doc.dimstyles:
        import copy
        base = load_style(doc, s.style, copy.copy(s))
        mine = override_of(s, doc)
        return s.style, ({} if _same(override_of(base, doc), mine) else mine)
    ensure_style(doc)
    return STYLE, override_of(s, doc)


def style_and_override(ed):
    return style_override(ed.dim, ed.cad.doc)


def rerender(dims):
    """Ölçüleri kendi stil ve geçersiz kılmalarıyla yeniden çizer (stil değişince): (eskiler, yeniler)."""
    from ezdxf.entities import DimStyleOverride
    from .dimbreak import reapply
    olds, news = [], []
    for d in dims:
        try:
            nd = d.copy()
            o = DimStyleOverride(nd)
            if d.dxf.get("dimtype", 0) & 128 and d.dxf.hasattr("text_midpoint"):
                o.user_location_override(d.dxf.text_midpoint)
            o.render()
            nd.virtual_block_content = None
            reapply(nd, d)
            olds.append(d)
            news.append(nd)
        except Exception:
            pass
    return olds, news


DIM_TYPES = ("DIMENSION", "ARC_DIMENSION", "LARGE_RADIAL_DIMENSION")


def restyle(dims, s, doc):
    """Mevcut ölçüleri ayarlara göre yeniden çizer: (eskiler, yeniler, başarısız sayısı).
    'Ayarlarım' (s.style=None): CAD_OLCU stili + ayarların geçersiz kılmaları; dosya stili: o stil, geçersiz kılmasız.
    Ölçülen değer, elle yazılmış metin, metin konumu ve kopukluk (DIMBREAK) korunur. editor.replace ile uygulanır."""
    from ezdxf.entities import DimStyleOverride
    from .dimbreak import reapply
    name, ov = style_override(s, doc)
    olds, news, failed = [], [], 0
    for d in dims:
        if not d.is_alive or d.dxftype() not in DIM_TYPES:
            continue
        try:
            nd = d.copy()
            nd.dxf.dimstyle = name
            if nd.has_xdata_list("ACAD", "DSTYLE"):
                nd.discard_xdata_list("ACAD", "DSTYLE")     # eski geçersiz kılmalar atılır (boş yazmak silmiyor)
            o = DimStyleOverride(nd)
            o.dimstyle_attribs.clear()
            if ov:
                o.update(dict(ov))
                o.commit()
            if d.dxf.get("dimtype", 0) & 128 and d.dxf.hasattr("text_midpoint"):
                o.user_location_override(d.dxf.text_midpoint)      # yazı elle taşınmışsa yerinde kalsın
            o.render()
            nd.virtual_block_content = None
            reapply(nd, d)
            olds.append(d)
            news.append(nd)
        except Exception:
            failed += 1
    return olds, news, failed


# ---- geometri ----
def orientation(p1, p2, loc):
    """Lineer ölçü yönü: 0 yatay, 90 dikey (konum noktasının noktalara göre durumundan)."""
    x0, x1, y0, y1 = min(p1[0], p2[0]), max(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[1], p2[1])
    dx = 0 if x0 <= loc[0] <= x1 else min(abs(loc[0] - x0), abs(loc[0] - x1))
    dy = 0 if y0 <= loc[1] <= y1 else min(abs(loc[1] - y0), abs(loc[1] - y1))
    return 0 if dy >= dx else 90


def aligned_distance(p1, p2, loc):
    """Hizalı ölçü çizgisinin p1→p2 doğrusuna işaretli uzaklığı (sol taraf +)."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) or 1.0
    return ((loc[0] - p1[0]) * -dy + (loc[1] - p1[1]) * dx) / L


def linear_lines(p1, p2, loc, angle):
    q1, q2 = ((p1[0], loc[1]), (p2[0], loc[1])) if angle == 0 else ((loc[0], p1[1]), (loc[0], p2[1]))
    return [[p1, q1], [p2, q2], [q1, q2]]


def aligned_lines(p1, p2, d):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) or 1.0
    n = (-dy / L, dx / L)
    q1, q2 = (p1[0] + n[0] * d, p1[1] + n[1] * d), (p2[0] + n[0] * d, p2[1] + n[1] * d)
    return [[p1, q1], [p2, q2], [q1, q2]]


# ---- araçlar ----
class DimTool(Tool):
    NAME = "ÖLÇÜ"
    text_override = "<>"

    def __init__(self, ed):
        super().__init__(ed)
        self.awaiting_text = False

    @property
    def text_input(self):
        return self.awaiting_text

    def on_text(self, text):
        if self.awaiting_text:
            self.text_override = text.strip() or "<>"
            self.awaiting_text = False
            self.ed.message.emit(f"Ölçü metni: {self.text_override}")
            self.ed.toolChanged.emit()
        elif text.strip().upper() == "T":
            self.awaiting_text = True
            self.ed.toolChanged.emit()
        else:
            super().on_text(text)

    def with_text_prompt(self, base):
        return "ÖLÇÜ  Ölçü metni (<> = ölçülen değer):" if self.awaiting_text else base

    def build(self, fn):
        self.ed.create_dim(fn)


class LinearTool(DimTool):
    ALIGNED = False

    def __init__(self, ed):
        super().__init__(ed)
        self.force = None          # 'H' / 'V' yazılarak yön zorlanabilir
        self.chain = None          # zincir: ('lin', açı, taban) / ('ali', mesafe)
        self.prev = None

    def prompt(self):
        name = "HİZALI ÖLÇÜ" if self.ALIGNED else "ÖLÇÜ"
        if self.awaiting_text:
            return self.with_text_prompt("")
        if self.chain:
            return f"{name}  Sonraki ölçü noktası (Enter: bitir):"
        return [f"{name}  Birinci uzantı noktası:", f"{name}  İkinci uzantı noktası:",
                f"{name}  Ölçü çizgisi konumu (T: metin" + ("" if self.ALIGNED else ", H/V: yön") + "):"][len(self.pts)]

    def last(self):
        return self.prev if self.chain else (self.pts[-1] if self.pts else None)

    def on_text(self, text):
        t = text.strip().upper()
        if not self.ALIGNED and len(self.pts) == 2 and t in ("H", "V"):
            self.force = 0 if t == "H" else 90
            self.ed.message.emit("Yön: " + ("yatay" if t == "H" else "dikey"))
            return
        super().on_text(text)

    def _angle(self, p1, p2, loc):
        return self.force if self.force is not None else orientation(p1, p2, loc)

    def _make(self, p1, p2, loc):
        txt = self.text_override
        if self.ALIGNED:
            d = aligned_distance(p1, p2, loc)
            self.build(lambda m, a, st, ov: m.add_aligned_dim(p1=p1, p2=p2, distance=d, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
            return ("ali", d)
        ang = self._angle(p1, p2, loc)
        self.build(lambda m, a, st, ov: m.add_linear_dim(base=loc, p1=p1, p2=p2, angle=ang, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        return ("lin", ang, loc[1] if ang == 0 else loc[0])

    def on_point(self, p):
        if self.awaiting_text:
            return
        if self.chain:                      # zincir: önceki ikinci nokta → yeni nokta, aynı ölçü çizgisi
            if math.dist(p, self.prev) < 1e-9:
                return
            if self.chain[0] == "ali":
                loc = _aligned_loc(self.prev, p, self.chain[1])
            else:
                loc = (p[0], self.chain[2]) if self.chain[1] == 0 else (self.chain[2], p[1])
            self._make(self.prev, p, loc)
            self.prev = p
            return
        if len(self.pts) < 2:
            if not self.pts or math.dist(p, self.pts[-1]) > 1e-9:
                self.pts.append(p)
                self.ed.toolChanged.emit()
            return
        self.chain = self._make(self.pts[0], self.pts[1], p)
        self.prev = self.pts[1]
        self.ed.toolChanged.emit()

    def preview(self, cur):
        if self.chain:
            if self.chain[0] == "ali":
                return aligned_lines(self.prev, cur, self.chain[1])
            loc = (cur[0], self.chain[2]) if self.chain[1] == 0 else (self.chain[2], cur[1])
            return linear_lines(self.prev, cur, loc, self.chain[1])
        if len(self.pts) == 1:
            return [[self.pts[0], cur]]
        if len(self.pts) == 2:
            if self.ALIGNED:
                return aligned_lines(self.pts[0], self.pts[1], aligned_distance(self.pts[0], self.pts[1], cur))
            return linear_lines(self.pts[0], self.pts[1], cur, self._angle(self.pts[0], self.pts[1], cur))
        return []


def _aligned_loc(p1, p2, d):
    """Hizalı ölçü çizgisi üzerinde bir nokta (zincir için)."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) or 1.0
    return (p1[0] - dy / L * d, p1[1] + dx / L * d)


class BaselineTool(DimTool):
    """Taban çizgili ölçü: önceki lineer/hizalı ölçünün ilk uzantı noktasından başlar,
    her yeni nokta bir öncekinin dışına (ölçü aralığı kadar) yeni bir ölçü çizgisi ekler."""
    NAME = "TABAN ÖLÇÜ"

    def __init__(self, ed):
        super().__init__(ed)
        self.base = None            # (p1, aligned, açı, işaretli uzaklık, sonraki ölçü çizgisi için yön işareti)
        self.off = 0.0

    def begin(self):
        e = self.ed.last_dim_entity()
        if e is not None and not self._load(e):
            e = None
        if e is None:
            self.ed.message.emit("Taban ölçü için önce bir lineer ya da hizalı ölçü çizin (ya da S yazıp birini seçin).")

    def _load(self, e):
        from .grips import _aligned
        d = e.dxf
        if e.dxftype() != "DIMENSION" or d.dimtype & 7 not in (0, 1):
            return False
        p1, p2, base = ((d.defpoint2.x, d.defpoint2.y), (d.defpoint3.x, d.defpoint3.y), (d.defpoint.x, d.defpoint.y))
        al = _aligned(d)
        a = math.atan2(p2[1] - p1[1], p2[0] - p1[0]) if al else math.radians(d.angle)
        nx, ny = -math.sin(a), math.cos(a)
        off = (base[0] - p1[0]) * nx + (base[1] - p1[1]) * ny
        self.base, self.off = (p1, al, a), off
        self.sel = e
        self.ed.toolChanged.emit()
        return True

    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        if self.base is None:
            return "TABAN ÖLÇÜ  Taban ölçüyü seçin (lineer/hizalı ölçüye tıklayın):"
        return "TABAN ÖLÇÜ  Sonraki ölçü noktası (T: metin, S: taban seç, Enter: bitir):"

    def last(self):
        return self.base[0] if self.base else None

    def on_text(self, text):
        if text.strip().upper() == "S":
            self.base = None
            self.ed.toolChanged.emit()
            return
        super().on_text(text)

    def _next_off(self):
        return self.off + (self.ed.dim.base_gap if self.off >= 0 else -self.ed.dim.base_gap)

    def on_point(self, p):
        if self.awaiting_text:
            return
        ed = self.ed
        if self.base is None:
            tol = 10.0 / max(ed.scale, 1e-12)
            e = ed.pick(p, tol) or ed.pick(getattr(ed, "raw", p), tol)
            if e is None or not self._load(e):
                ed.message.emit("Lineer ya da hizalı bir ölçü seçin.")
            return
        p1, aligned, a = self.base
        if math.dist(p, p1) < 1e-9:
            return
        off, txt = self._next_off(), self.text_override
        if aligned:
            a = math.atan2(p[1] - p1[1], p[0] - p1[0])
            ed.create_dim(lambda m, at, st, ov: m.add_aligned_dim(p1=p1, p2=p, distance=off, text=txt, dimstyle=st, override=dict(ov), dxfattribs=at))
        else:
            nx, ny = -math.sin(a), math.cos(a)
            loc = (p1[0] + nx * off, p1[1] + ny * off)
            ang = math.degrees(a)
            ed.create_dim(lambda m, at, st, ov: m.add_linear_dim(base=loc, p1=p1, p2=p, angle=ang, text=txt, dimstyle=st, override=dict(ov), dxfattribs=at))
        self.off = off

    def preview(self, cur):
        if self.base is None:
            return []
        p1, aligned, a = self.base
        off = self._next_off()
        if aligned:
            return aligned_lines(p1, cur, off)
        nx, ny = -math.sin(a), math.cos(a)
        k = (cur[0] - p1[0]) * nx + (cur[1] - p1[1]) * ny
        q1 = (p1[0] + nx * off, p1[1] + ny * off)
        q2 = (cur[0] + nx * (off - k), cur[1] + ny * (off - k))
        return [[p1, q1], [cur, q2], [q1, q2]]


class AlignedTool(LinearTool):
    ALIGNED = True


def _pick_round(ed, pt, tol):
    """İmlecin altındaki en yakın daire/yay (ölçü gibi diğer nesneler atlanır)."""
    ed.ensure_index()
    best, bd = None, tol
    for e, g in ed.index.query((pt[0] - tol, pt[1] - tol, pt[0] + tol, pt[1] + tol)):
        if e.dxftype() in ("CIRCLE", "ARC") and ed._selectable(e) and g.distance(pt) <= bd:
            best, bd = e, g.distance(pt)
    return best


class RadialTool(DimTool):
    DIAMETER = False

    def __init__(self, ed):
        super().__init__(ed)
        self.target = None

    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        name = "ÇAP ÖLÇÜSÜ" if self.DIAMETER else "YARIÇAP ÖLÇÜSÜ"
        return f"{name}  Daire ya da yay seçin:" if self.target is None else f"{name}  Ölçü çizgisi konumu (T: metin):"

    def on_point(self, p):
        if self.awaiting_text:
            return
        ed = self.ed
        if self.target is None:
            tol = 10.0 / max(ed.scale, 1e-12)
            e = _pick_round(ed, p, tol) or _pick_round(ed, getattr(ed, "raw", p), tol)
            if e is None:
                ed.message.emit("Daire ya da yay seçin.")
                return
            self.target = e
            ed.set_selection([e])
            ed.toolChanged.emit()
            return
        c, r = self.target.dxf.center, self.target.dxf.radius
        center = (c.x, c.y)
        ang = math.degrees(math.atan2(p[1] - center[1], p[0] - center[0]))
        loc = p if math.dist(p, center) > r else None
        txt, diam = self.text_override, self.DIAMETER
        if diam:
            ed.create_dim(lambda m, a, st, ov: m.add_diameter_dim(center=center, radius=r, angle=ang, location=loc, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        else:
            ed.create_dim(lambda m, a, st, ov: m.add_radius_dim(center=center, radius=r, angle=ang, location=loc, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        ed.clear_selection()
        ed.end_tool()

    def preview(self, cur):
        if self.target is None:
            return []
        c = self.target.dxf.center
        return [[(c.x, c.y), cur]]


class DiameterTool(RadialTool):
    DIAMETER = True


class AngularTool(DimTool):
    def prompt(self):
        if self.awaiting_text:
            return self.with_text_prompt("")
        return ["AÇI ÖLÇÜSÜ  Köşe (tepe) noktası:", "AÇI ÖLÇÜSÜ  Birinci kol üzerinde nokta:",
                "AÇI ÖLÇÜSÜ  İkinci kol üzerinde nokta:", "AÇI ÖLÇÜSÜ  Yay konumu (T: metin):"][len(self.pts)]

    def on_point(self, p):
        if self.awaiting_text:
            return
        if len(self.pts) < 3:
            if not self.pts or math.dist(p, self.pts[-1]) > 1e-9:
                self.pts.append(p)
                self.ed.toolChanged.emit()
            return
        c, p1, p2 = self.pts
        a1, a2 = math.atan2(p1[1] - c[1], p1[0] - c[0]), math.atan2(p2[1] - c[1], p2[0] - c[0])
        al = math.atan2(p[1] - c[1], p[0] - c[0])
        span = (a2 - a1) % (2 * math.pi)
        if (al - a1) % (2 * math.pi) > span:       # konum, saat yönünün tersine p1→p2 yayının dışında: öbür yayı ölç
            p1, p2 = p2, p1
        txt = self.text_override
        self.ed.create_dim(lambda m, a, st, ov: m.add_angular_dim_3p(base=p, center=c, p1=p1, p2=p2, text=txt, dimstyle=st, override=dict(ov), dxfattribs=a))
        self.ed.end_tool()

    def preview(self, cur):
        if not self.pts:
            return []
        out = [[self.pts[0], q] for q in self.pts[1:]]
        c = self.pts[0]
        if len(self.pts) == 3:
            r = math.dist(c, cur)
            a1, a2 = (math.atan2(q[1] - c[1], q[0] - c[0]) for q in self.pts[1:3])
            al = math.atan2(cur[1] - c[1], cur[0] - c[0])
            if (al - a1) % (2 * math.pi) > (a2 - a1) % (2 * math.pi):
                a1, a2 = a2, a1
            sweep = (a2 - a1) % (2 * math.pi)
            out.append([(c[0] + r * math.cos(a1 + sweep * i / 48), c[1] + r * math.sin(a1 + sweep * i / 48)) for i in range(49)])
        else:
            out.append([self.pts[-1], cur])
        return out


tools.TOOLS.update({"dim": LinearTool, "dimaligned": AlignedTool, "dimradius": RadialTool,
                    "dimdiameter": DiameterTool, "dimangular": AngularTool, "dimbaseline": BaselineTool})
