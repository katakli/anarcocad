"""Düzenleme çekirdeği: seçim, geri al/yinele, nesne yakalama, komutlar ve aktif araç."""
import math

from PySide6.QtCore import QObject, Signal

from . import assoc, attribs, dimension, dimextra, drawmore, extras, layertools, measure, modify, modify2, blocklib, mleader, printdialog, refedit, pdfimport, dimbreak, shapes, tablo, xref, infinite, props, splinetool, vptools, texttool, tools  # noqa: F401  (araç modülleri tools.TOOLS'a kaydolur)
from .geometry import seg_dist, SpatialIndex, nearest_on_seg, snap_points
from .grips import MAX_GRIP_ENTITIES, GripTool, grips_for

# Komut adları (büyük harfe ve ASCII'ye çevrilmiş) -> araç/işlem
ALIASES = {
    "L": "line", "LINE": "line", "CIZGI": "line",
    "PL": "pline", "PLINE": "pline", "POLYLINE": "pline", "POLIGON": "pline",
    "C": "circle", "CIRCLE": "circle", "DAIRE": "circle",
    "A": "arc", "ARC": "arc", "YAY": "arc",
    "REC": "rect", "RECT": "rect", "RECTANG": "rect", "DIKDORTGEN": "rect",
    "E": "erase", "ERASE": "erase", "DEL": "erase", "SIL": "erase",
    "U": "undo", "UNDO": "undo", "GERIAL": "undo",
    "REDO": "redo", "YINELE": "redo",
    "M": "move", "MOVE": "move", "TASI": "move",
    "CO": "copy", "CP": "copy", "COPY": "copy", "KOPYALA": "copy",
    "RO": "rotate", "ROTATE": "rotate", "DONDUR": "rotate",
    "SC": "scale", "SCALE": "scale", "OLCEKLE": "scale",
    "MI": "mirror", "MIRROR": "mirror", "AYNALA": "mirror",
    "O": "offset", "OFFSET": "offset", "OTELE": "offset",
    "TR": "trim", "TRIM": "trim", "KIRP": "trim",
    "EX": "extend", "EXTEND": "extend", "UZAT": "extend",
    "X": "explode", "EXPLODE": "explode", "PARCALA": "explode",
    "S": "stretch", "STRETCH": "stretch", "GERDIR": "stretch",
    "B": "block", "BLOCK": "block", "BLOK": "block",
    "I": "insert", "INSERT": "insert", "EKLE": "insert",
    "OS": "osnap", "OSNAP": "osnap", "YAKALA": "osnap",
    "ORTHO": "ortho", "ORTO": "ortho",
    "P": "pan", "PAN": "pan", "KAYDIR": "pan",
    "DIM": "dim", "DLI": "dim", "DIMLINEAR": "dim", "OLCU": "dim",
    "DAL": "dimaligned", "DIMALIGNED": "dimaligned", "HIZALI": "dimaligned",
    "DRA": "dimradius", "DIMRADIUS": "dimradius", "YARICAP": "dimradius",
    "DDI": "dimdiameter", "DIMDIAMETER": "dimdiameter", "CAP": "dimdiameter",
    "DAN": "dimangular", "DIMANGULAR": "dimangular", "ACI": "dimangular",
    "DBA": "dimbaseline", "DIMBASELINE": "dimbaseline", "TABAN": "dimbaseline",
    "DT": "text", "TEXT": "text", "YAZI": "text", "MT": "mtext", "T": "mtext", "MTEXT": "mtext", "COKYAZI": "mtext",
    "ST": "textstyle", "STYLE": "textstyle", "YAZISTIL": "textstyle", "YAZISTILI": "textstyle",
    "LT": "linetypes", "LINETYPE": "linetypes", "CIZGITIPI": "linetypes",
    "ATTSYNC": "attsync", "NITELIKESITLE": "attsync", "ATT": "attdef", "ATTDEF": "attdef", "NITELIK": "attdef",
    "EATTEDIT": "textedit", "ATE": "textedit", "NITELIKDUZENLE": "textedit",
    "DDEDIT": "textedit", "ED": "textedit", "YAZIDUZENLE": "textedit",
    "PLOT": "print", "PRINT": "print", "YAZDIR": "print", "YAZ": "print",
    "DIMSTYLE": "dimstyle", "OLCUAYAR": "dimstyle", "DST": "dimstyle",
    "F": "fillet", "FILLET": "fillet", "KOSEYUVARLA": "fillet", "CHA": "chamfer", "CHAMFER": "chamfer", "PAH": "chamfer",
    "AR": "array", "ARRAY": "array", "DIZI": "array", "BR": "break", "BREAK": "break", "KOPAR": "break",
    "J": "join", "JOIN": "join", "BIRLESTIR": "join", "MA": "matchprop", "MATCHPROP": "matchprop", "OZELLIKAKTAR": "matchprop",
    "PENCERE": "viewport", "MV": "viewport", "MVIEW": "viewport", "PENOLCEK": "vpscale", "VPS": "vpscale", "VPSCALE": "vpscale", "XL": "xline", "XLINE": "xline", "YARDIMCI": "xline", "RAY": "ray", "SPL": "spline", "SPLINE": "spline", "EGRI": "spline", "LE": "leader", "LEADER": "leader", "OK": "leader", "POL": "polygon", "POLYGON": "polygon", "COKGEN": "polygon", "EL": "ellipse", "ELLIPSE": "ellipse", "ELIPS": "ellipse",
    "PO": "point", "POINT": "point", "NOKTA": "point", "H": "hatch", "BH": "hatch", "HATCH": "hatch", "TARAMA": "hatch",
    "DI": "dist", "DIST": "dist", "MESAFE": "dist", "AA": "area", "AREA": "area", "ALAN": "area", "LI": "list", "LIST": "list", "LISTE": "list",
    "ID": "id", "KOORDINAT": "id", "ZW": "zoomwin", "ZPENCERE": "zoomwin", "ZP": "zoomprev", "ZONCEKI": "zoomprev",
    "OP": "options", "OPTIONS": "options", "SECENEKLER": "options",
    "Z": "fit", "ZE": "fit", "ZOOM": "fit", "SIGDIR": "fit",
    "HIDEOBJECTS": "hide", "HIDE": "hide", "GIZLE": "hide", "ISOLATEOBJECTS": "isolate", "ISO": "isolate", "IZOLE": "isolate",
    "UNISOLATEOBJECTS": "unisolate", "UNISO": "unisolate", "GOSTER": "unisolate", "SELECTSIMILAR": "selsimilar", "SS": "selsimilar", "BENZERSEC": "selsimilar",
    "QSELECT": "qselect", "QS": "qselect", "HIZLISEC": "qselect", "LENGTHEN": "lengthen", "LEN": "lengthen", "UZUNLUK": "lengthen",
    "OVERKILL": "overkill", "OV": "overkill", "CAKISAN": "overkill",
    "LAYISO": "layiso", "LAYUNISO": "layuniso", "LAYOFF": "layoff", "LAYFRZ": "layfrz", "LAYLCK": "laylck", "LAYULK": "layulk", "LAYON": "layon", "LAYTHW": "laythw",
    "DOR": "dimordinate", "DIMORDINATE": "dimordinate", "KOORDINATOLCU": "dimordinate", "DAR": "dimarc", "DIMARC": "dimarc", "YAYBOYU": "dimarc",
    "DSP": "dimspace", "DIMSPACE": "dimspace", "OLCUARALIK": "dimspace",
    "DO": "donut", "DONUT": "donut", "HALKA": "donut", "REVCLOUD": "revcloud", "BULUT": "revcloud", "WIPEOUT": "wipeout", "MASKE": "wipeout",
    "BO": "boundary", "BOUNDARY": "boundary", "SINIR": "boundary", "GD": "gradient", "GRADIENT": "gradient", "DEGRADE": "gradient",
    "XA": "xattach", "XATTACH": "xattach", "XREFEKLE": "xattach", "XR": "xrefmgr", "XREF": "xrefmgr", "XREFYONETICI": "xrefmgr",
    "WB": "wblock", "WBLOCK": "wblock", "BLOKYAZ": "wblock", "BL": "blocklib", "BLOCKLIBRARY": "blocklib", "BLOKKITAPLIGI": "blocklib",
    "MLA": "mleaderalign", "MLEADERALIGN": "mleaderalign", "LEADERHIZALA": "mleaderalign", "MLC": "mleadercollect", "MLEADERCOLLECT": "mleadercollect", "LEADERTOPLA": "mleadercollect",
    "MLD": "mleader", "MLEADER": "mleader", "COKLULEADER": "mleader", "MLS": "mleaderstyle", "MLEADERSTYLE": "mleaderstyle",
    "TBL": "table", "TABLE": "table", "TABLO": "table", "TBD": "tableedit", "TABLEDIT": "tableedit", "TABLODUZENLE": "tableedit",
    "DL": "datalink", "DATALINK": "datalink", "VERIBAGLA": "datalink", "DLU": "datalinkupdate", "DATALINKUPDATE": "datalinkupdate", "VERIGUNCELLE": "datalinkupdate",
    "EATTEXT": "extract", "DATAEXTRACTION": "extract", "VERICIKAR": "extract",
    "DIMBREAK": "dimbreak", "DBR": "dimbreak", "OLCUKES": "dimbreak", "DIMJOGGED": "dimjogged", "DJO": "dimjogged", "JOG": "dimjogged", "KIRIKYARICAP": "dimjogged",
    "PDFIMPORT": "pdfimport", "PDFAL": "pdfimport", "IMPORTPDF": "pdfimport",
    "REGEN": "regen", "RE": "regen", "YENIDENCIZ": "regen", "REGENALL": "regenall", "REA": "regenall",
    "PUBLISH": "publish", "TOPLUBAS": "publish", "PDFBOOK": "publish",
    "SCRIPT": "script", "SCR": "script", "KOMUTDOSYASI": "script",
    "REFEDIT": "refedit", "BLOKDUZENLE": "refedit", "BEDIT": "refedit", "REFCLOSE": "refclose", "BLOKKAPAT": "refclose", "BCLOSE": "refclose",
    "LAYMCH": "laymch", "LAYMCUR": "laymcur", "LAYCUR": "laycur", "LAYMRG": "laymrg", "LAYERSTATE": "layerstate", "LAS": "layerstate", "KATMANDURUMU": "layerstate",
}
SNAP_LABELS = {"uç": "uç nokta", "orta": "orta nokta", "merkez": "merkez", "çeyrek": "çeyrek nokta", "kesişim": "kesişim", "ekleme": "ekleme noktası",
               "dik": "dik (perpendicular)", "uzantı": "uzantı", "paralel": "paralel", "teğet": "teğet", "yakın": "en yakın", "nokta": "nokta (node)", "-": "yok (bu nokta için yakalama kapalı)"}
SNAP_TOKENS = {"END": "uç", "ENDP": "uç", "UC": "uç", "MID": "orta", "CEN": "merkez", "QUA": "çeyrek", "CEYREK": "çeyrek",
               "INT": "kesişim", "KESISIM": "kesişim", "INS": "ekleme", "EKLEME": "ekleme", "PER": "dik", "DIK": "dik", "TAN": "teğet", "TEGET": "teğet",
               "NEA": "yakın", "YAKIN": "yakın", "EXT": "uzantı", "UZANTI": "uzantı", "PAR": "paralel", "PARALEL": "paralel", "NOD": "nokta", "NOKTA": "nokta", "NON": "-", "NONE": "-", "YOK": "-"}
_TR = str.maketrans("İıŞşĞğÜüÖöÇç", "IiSsGgUuOoCc")


def norm_cmd(text):
    return text.strip().translate(_TR).upper()


class Ref:
    """Bir mantıksal varlığın yaşam döngüsü. Nesne silinip yeniden eklendiğinde .e yeni nesneyi gösterir;
    böylece geri al/yinele yığınındaki tüm işlemler aynı varlığı doğru bulur."""
    __slots__ = ("e", "snap")

    def __init__(self, e):
        self.e, self.snap = e, None


class Editor(QObject):
    changed = Signal(list, list)       # eklenen varlıklar, silinen varlıklar
    selectionChanged = Signal()
    toolChanged = Signal()
    message = Signal(str)
    fitRequested = Signal()
    zoomWindowRequested = Signal(float, float, float, float)
    zoomPrevRequested = Signal()
    dimSettingsRequested = Signal()
    printRequested = Signal()
    dialogRequested = Signal(str)       # 'textstyle' / 'linetypes' / 'textedit'
    panRequested = Signal()
    layersChanged = Signal()           # katman durumları programla değişti (katman aracı / durum geri yükleme)
    modesChanged = Signal()            # nesne yakalama / ortho açıldı-kapandı (F3, F8, OS komutu)

    def __init__(self, cad, space=None):
        super().__init__()
        self.cad = cad
        self.space = space if space is not None else cad.msp      # model uzayı ya da bir düzen (paper space)
        self.paper = space is not None
        self.model_box = None           # düzende: yeni pencerelerde gösterilecek model alanı (x0, y0, x1, y1)
        self.index = SpatialIndex()
        self._assoc_tab = None         # uid -> [ölçü] (ilişkili ölçüler; ilk kullanımda kurulur)
        self._snap_ent = {}            # son yakalanan noktalar -> nesne (ölçü bağı için)
        self.assoc_on = True           # ölçüleri nesnelere bağla
        self.selection = []
        self.pick_top = False          # True: örtüşen nesnelerde en üstte çizileni seç (aksi halde en yakın)
        self._cycle = None             # seçim döngüsü: (nokta, adaylar, sıra)
        self.sel_mode = None           # yazılı seçim modu: {"mode": "F"/"WP"/"CP", "pts": [...]}
        self.layer = "0"
        self.cur_color, self.cur_linetype, self.cur_lineweight = props.BYLAYER_COLOR, props.BYLAYER, props.LW_BYLAYER
        self.poly_n, self.poly_inscribed = 6, True
        self.hatch = {"name": "ANSI31", "scale": 1.0, "angle": 0.0}
        self.fillet_r = 0.0                 # FILLET yarıçapı
        self.chamfer = (0.0, 0.0)           # CHAMFER mesafeleri
        self.cur_ltscale = 1.0              # CELTSCALE: yeni nesnelerin çizgi tipi ölçeği
        self.tool = None
        self.last_command = None
        self.cursor = (0.0, 0.0)       # snap/ortho uygulanmış son imleç konumu
        self.snap_hit = None           # (x, y, tür) o anki yakalama
        self.osnap = True
        self.snap_kinds = {"uç", "orta", "merkez", "çeyrek", "ekleme", "kesişim", "nokta"}   # "yakın", "dik", "teğet" isteğe bağlı
        self.acq_ext = []              # uzantı yakalama: üzerinden geçilen uç noktalar [(nokta, birim yön)]
        self.acq_par = None            # paralel yakalama: üzerinden geçilen doğrunun birim yönü
        self.snap_guide = None         # uzantı/paralel yakalamada çizilecek kılavuz çizgi (a, b)
        self.snap_override = None      # tek seferlik yakalama (END/MID… yazılınca ya da Shift+sağ tık menüsü): tür kümesi
        self.ortho = False
        self.scale = 1.0               # görünümün yakınlaştırması (piksel/birim); görünüm günceller
        self._undo, self._redo = [], []
        self._refs = {}                # id(canlı varlık) -> Ref
        self.dim = dimension.DimSettings(cad.doc)
        self.text = texttool.TextSettings(self)
        self.pending = None            # pencereye aktarılacak veri (çok satırlı yazı kutusu / düzenlenecek yazı)
        self.print_window_cb = None    # yazdırma penceresi seçilince çağrılır
        self._last_dim = None          # son çizilen ölçünün Ref'i (taban ölçü için)
        self.raw = (0.0, 0.0)          # imlecin ham (yakalamasız) konumu
        self.hover_grip = None         # imlecin üstünde durduğu tutamak
        self._grip_cache = (None, [])

    # ---- indeks / seçim ----
    def ensure_index(self):
        if not self.index.built:
            self.index.build(self.space)

    def _selectable(self, e):
        if e.dxf.get("invisible", 0):
            return False                              # gizlenmiş nesne seçilmez
        re_ = getattr(self, "refedit", None)
        if re_ is not None and id(e) in re_["outside"]:
            return False                              # blok yerinde düzenlenirken çizimin geri kalanı kilitli
        try:
            layer = self.cad.doc.layers.get(e.dxf.layer)
            return layer.is_on() and not layer.is_frozen() and not layer.is_locked()
        except Exception:
            return True

    def pick_candidates(self, pt, tol):
        """İmlecin altındaki (tol içindeki) seçilebilir nesneler: [(mesafe, nesne)]."""
        self.ensure_index()
        out = []
        for e, g in self.index.query((pt[0] - tol, pt[1] - tol, pt[0] + tol, pt[1] + tol)):
            if not self._selectable(e):
                continue
            d = g.distance(pt)
            if d <= tol:
                out.append((d, (g.bbox[2] - g.bbox[0]) * (g.bbox[3] - g.bbox[1]), e))
        return out

    @staticmethod
    def _draw_rank(e):
        try:
            return int(e.dxf.handle, 16)          # çizim sırası ≈ oluşturma sırası (tutamak sayısı artar)
        except Exception:
            return 0

    def pick(self, pt, tol):
        """Tıklanan nesne. pick_top kapalıyken en yakın (eşitse küçük kutulu), açıkken en üstte çizilen."""
        c = self.pick_candidates(pt, tol)
        if not c:
            return None
        if self.pick_top:
            return max(c, key=lambda t: self._draw_rank(t[2]))[2]
        return min(c, key=lambda t: (t[0], t[1]))[2]

    def pick_all(self, pt, tol):
        """İmleç altındaki tüm nesneler, pick'in seçeceği en başta (seçim döngüsü için)."""
        c = self.pick_candidates(pt, tol)
        if self.pick_top:
            c.sort(key=lambda t: -self._draw_rank(t[2]))
        else:
            c.sort(key=lambda t: (t[0], t[1]))
        return [t[2] for t in c]

    def cycle_pick(self, pt, tol):
        """Aynı yere tekrar tıklayınca (ya da Shift+Boşluk) bir sonraki nesneyi seçer; tek nesne varsa onu."""
        cyc = self._cycle
        if cyc and math.hypot(cyc[0][0] - pt[0], cyc[0][1] - pt[1]) <= tol:
            lst, i = cyc[1], (cyc[2] + 1) % len(cyc[1])
            lst = [e for e in lst if e.is_alive] or lst
        else:
            lst, i = self.pick_all(pt, tol), 0
        if not lst:
            self._cycle = None
            return None
        self._cycle = (pt, lst, i % len(lst))
        return lst[i % len(lst)]

    def select_window(self, rect, crossing):
        self.ensure_index()
        x0, y0, x1, y1 = rect
        out = []
        for e, g in self.index.query(rect):
            b = g.bbox
            inside = b[0] >= x0 and b[2] <= x1 and b[1] >= y0 and b[3] <= y1
            if (inside or (crossing and g.touches(rect))) and self._selectable(e):
                out.append(e)
        return out

    def select_fence(self, pts):
        """Çit çizgisinin değdiği nesneler."""
        self.ensure_index()
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        rect = (min(xs), min(ys), max(xs), max(ys))
        return [e for e, g in self.index.query(rect) if self._selectable(e) and g.hits_polyline(pts)]

    def select_polygon(self, poly, crossing):
        """Pencere çokgeni (WP: tamamen içinde) ya da değen çokgen (CP: içinde ya da çizgisine değen)."""
        self.ensure_index()
        xs, ys = [q[0] for q in poly], [q[1] for q in poly]
        rect = (min(xs), min(ys), max(xs), max(ys))
        closed = list(poly) + [poly[0]]
        out = []
        for e, g in self.index.query(rect):
            if not self._selectable(e):
                continue
            if g.inside_polygon(poly) or (crossing and (g.hits_polyline(closed) or self._poly_in_geo(g, poly[0]))):
                out.append(e)
        return out

    @staticmethod
    def _poly_in_geo(g, p):
        """Çokgenin bir köşesi nesnenin dolu bölgesinde mi (CP çokgeni dolgunun içindeyse)."""
        return g.distance(p) == 0.0

    # ---- yazılı seçim modları (F: çit, WP/CP: çokgen) ----
    SEL_MODES = {"F": "Çit", "FENCE": "Çit", "CIT": "Çit", "WP": "Pencere çokgeni", "CP": "Değen çokgen"}

    def begin_sel_mode(self, key):
        self.sel_mode = {"mode": {"FENCE": "F", "CIT": "F"}.get(key, key), "pts": []}
        self.message.emit(f"{self.SEL_MODES[key]}: noktaları tıklayın/yazın, Enter: tamam, Esc: iptal")
        self.toolChanged.emit()

    def sel_mode_point(self, p):
        if self.sel_mode:
            if not self.sel_mode["pts"] or p != self.sel_mode["pts"][-1]:
                self.sel_mode["pts"].append(p)
            self.toolChanged.emit()

    def finish_sel_mode(self):
        m, self.sel_mode = self.sel_mode, None
        if m is None:
            return []
        pts = m["pts"]
        if m["mode"] == "F":
            ents = self.select_fence(pts) if len(pts) >= 2 else []
        else:
            ents = self.select_polygon(pts, m["mode"] == "CP") if len(pts) >= 3 else []
        self.set_selection(ents, add=True)
        self.message.emit(f"{len(ents)} nesne seçildi")
        self.toolChanged.emit()
        return ents

    def set_selection(self, ents, add=False):
        cur = list(self.selection) if add else []
        for e in ents:
            if e in cur and add:
                cur.remove(e)          # Shift ile tekrar tıklayınca seçimden çıkar
            elif e not in cur:
                cur.append(e)
        self.selection = cur
        self.selectionChanged.emit()

    def clear_selection(self):
        if self.selection:
            self.selection = []
            self.selectionChanged.emit()

    # ---- tutamaçlar ----
    def get_grips(self):
        """Seçili nesnelerin tutamakları (seçim değişmedikçe önbellekten)."""
        sel = [x for x in self.selection if x.is_alive]
        key = tuple(id(x) for x in sel)
        if self._grip_cache[0] != key:
            gs = [g for x in sel for g in grips_for(x)] if 0 < len(sel) <= MAX_GRIP_ENTITIES else []
            self._grip_cache = (key, gs)
        return self._grip_cache[1]

    def grip_at(self, pt, tol):
        best, bd = None, tol
        for g in self.get_grips():
            d = math.hypot(g.pt[0] - pt[0], g.pt[1] - pt[1])
            if d <= bd:
                best, bd = g, d
        return best

    def start_grip(self, grip):
        self.end_tool(quiet=True)
        self.tool = GripTool(self, grip)
        self.hover_grip = None
        self.toolChanged.emit()

    # ---- nesne yakalama / ortho ----
    def snap(self, pt, aperture):
        """İmleç noktasına yakalama ve ortho uygular; self.snap_hit'i günceller."""
        self.snap_hit = self.snap_guide = None
        kinds = self.snap_override if self.snap_override else (self.snap_kinds if self.osnap else set())
        if self.tool is not None and kinds:
            hit = self._snap_point(pt, aperture, kinds)
            if hit:
                self.snap_hit = hit
                return (hit[0], hit[1])
        last = self.tool.last() if self.tool else None
        if self.ortho and last:
            dx, dy = pt[0] - last[0], pt[1] - last[1]
            return (pt[0], last[1]) if abs(dx) >= abs(dy) else (last[0], pt[1])
        return pt

    def _snap_point(self, pt, ap, kinds):
        self.ensure_index()
        cands = [(e, g) for e, g in self.index.query((pt[0] - ap, pt[1] - ap, pt[0] + ap, pt[1] + ap)) if self._selectable(e)]
        best = None                       # (öncelik, uzaklık, (x, y, tür))

        best_e = None

        def offer(prio, x, y, kind, ent=None):
            nonlocal best, best_e
            d = math.hypot(x - pt[0], y - pt[1])
            if kind in ("dik", "teğet") and not deferred_offer[0]:
                # imleç nesnenin üstündeyken dik ayak / teğet noktası uzakta olabilir: nesneye yakınlık yeterli.
                # Öncelik: imlecin dibindeki uç/orta/çeyrek… (0) > dik/teğet (0.5) > en yakın (1)
                prio = 0.5
            elif d > ap:
                return
            if best is None or (prio, d) < best[:2]:
                best = (prio, d, (x, y, kind))
                best_e = ent

        from . import osnap
        deferred_offer = [False]          # ertelenmiş dik/teğet önerisi imlecin altındaki noktadır: normal uzaklık kuralı
        self._per_prim = {}
        near = []                         # imlece yakın analitik parçalar: (nesne, parça)
        for e, g in cands[:200]:
            pts_, prims_ = osnap.cached(e, g)
            for x, y, kind in pts_:
                if kind in kinds:
                    offer(0, x, y, kind, e)
            if len(near) < 400:
                near += [(e, p) for p in prims_ if osnap.prim_near(p, pt, ap)]
        segs = [(id(e), a, b) for e, p in near for a, b in osnap.as_lines(p)]   # uzantı / paralel kılavuzları için
        if "kesişim" in kinds:
            for i, (e1, p1) in enumerate(near):
                for e2, p2 in near[i + 1:]:
                    for q in osnap.intersections(p1, p2):
                        offer(0, q[0], q[1], "kesişim", e1)
        if "yakın" in kinds:
            for e, p in near:
                q = osnap.nearest(p, pt)
                if q:
                    offer(1, q[0], q[1], "yakın", e)
        last = self.tool.last() if self.tool else None
        deferring = getattr(self.tool, "defers_per", False) and (last is None or getattr(self.tool, "_defer_per", None) is not None)
        if deferring and ("dik" in kinds or "teğet" in kinds):
            # ertelenmiş dik/teğet: nokta nesneye tıklanır; sonraki nokta gelince gerçek dik ayağa / teğet noktasına kayar.
            # İkinci nokta da çembere teğetse iki çembere ortak teğet çizilir. Yayda ikisi de açıksa teğet öncelikli.
            for e, p in near:
                q = osnap.nearest(p, pt)
                if not q or p[0] == "P":
                    continue
                if "teğet" in kinds and p[0] == "A":
                    kind = "teğet"
                elif "dik" in kinds and last is None:
                    kind = "dik"
                else:
                    continue
                self._per_prim[(round(q[0], 9), round(q[1], 9))] = (kind, p)
                deferred_offer[0] = True
                offer(0.5, q[0], q[1], kind, e)
                deferred_offer[0] = False
        if getattr(self.tool, "_defer_per", None) is not None:
            last = None                       # son nokta henüz kesin değil: ondan dik/teğet hesaplanmaz
        if last and ("dik" in kinds or "teğet" in kinds):             # son noktaya göre: dik ayak ve teğet noktaları
            for e, p in near:
                if "dik" in kinds:
                    for q in osnap.perpendiculars(p, last):
                        offer(0, q[0], q[1], "dik", e)
                if "teğet" in kinds:
                    for q in osnap.tangents(p, last):
                        offer(0, q[0], q[1], "teğet", e)
        if "uzantı" in kinds or "paralel" in kinds:
            self._acquire_and_offer(pt, ap, kinds, cands, segs, last, offer)
        if best and best_e is not None:                  # hangi nesneye yakalandı (ölçü bağı için)
            if len(self._snap_ent) > 64:
                self._snap_ent.pop(next(iter(self._snap_ent)))
            self._snap_ent[(round(best[2][0], 6), round(best[2][1], 6))] = best_e
        if best and best[2][2] in ("uzantı", "paralel"):         # kılavuz çizgisi: edinilen noktadan yakalanan noktaya
            q = best[2]
            org = last if best[2][2] == "paralel" else min((a[0] for a in self.acq_ext), key=lambda o: math.dist(o, q[:2]), default=None)
            self.snap_guide = (org, q[:2]) if org else None
        return best[2] if best else None

    def _acquire_and_offer(self, pt, ap, kinds, cands, segs, last, offer):
        """Uzantı: uç noktasının üzerinden geçilince nokta 'edinilir', çizginin uzantısı boyunca yakalanır.
        Paralel: bir doğrunun üzerinden geçilince, son noktadan o doğruya paralel yön yakalanır."""
        if "uzantı" in kinds:
            for e, g in cands:
                if g.boxlike or not g.lines:
                    continue
                pts = g.lines[0]
                for end, nxt in ((pts[0], pts[1]), (pts[-1], pts[-2])):
                    if math.dist(end, pt) <= ap and math.dist(end, nxt) > 1e-12 and not (len(pts) > 2 and pts[0] == pts[-1]):
                        L = math.dist(end, nxt)
                        item = (end, ((end[0] - nxt[0]) / L, (end[1] - nxt[1]) / L))
                        if all(math.dist(a[0], end) > 1e-9 for a in self.acq_ext):
                            self.acq_ext = (self.acq_ext + [item])[-2:]
        if "paralel" in kinds and last:
            for _i, a, b in segs:
                L = math.dist(a, b)
                if L > 1e-12 and seg_dist(pt, a, b) <= ap:
                    self.acq_par = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        def ray_hit(o, u, both):
            t = (pt[0] - o[0]) * u[0] + (pt[1] - o[1]) * u[1]
            if t < 0 and not both:
                return None
            q = (o[0] + u[0] * t, o[1] + u[1] * t)
            return q if math.dist(q, pt) <= ap else None
        rays = []
        if "uzantı" in kinds:
            rays += [(o, u, False, "uzantı") for o, u in self.acq_ext]
        if "paralel" in kinds and last and self.acq_par:
            rays.append((last, self.acq_par, True, "paralel"))
        for o, u, both, kind in rays:
            q = ray_hit(o, u, both)
            if q and math.dist(q, o) > ap * 0.5:
                offer(1, q[0], q[1], kind)
        if "uzantı" in kinds and len(self.acq_ext) == 2:          # iki uzantının kesişimi
            (o1, u1), (o2, u2) = self.acq_ext
            den = u1[0] * u2[1] - u1[1] * u2[0]
            if abs(den) > 1e-9:
                t = ((o2[0] - o1[0]) * u2[1] - (o2[1] - o1[1]) * u2[0]) / den
                q = (o1[0] + u1[0] * t, o1[1] + u1[1] * t)
                if t > 0 and math.dist(q, pt) <= ap:
                    offer(0, q[0], q[1], "uzantı")

    @staticmethod
    def _offer_from_last(e, g, last, kinds, offer):
        t, d = e.dxftype(), e.dxf
        if t in ("CIRCLE", "ARC"):
            c, r = (d.center.x, d.center.y), d.radius
            a0, a1 = (math.radians(d.start_angle), math.radians(d.end_angle)) if t == "ARC" else (0.0, 2 * math.pi)
            sweep = (a1 - a0) % (2 * math.pi) or 2 * math.pi
            on_arc = lambda ang: t == "CIRCLE" or ((ang - a0) % (2 * math.pi)) <= sweep + 1e-9
            L = math.dist(last, c)
            if L < 1e-12:
                return
            base = math.atan2(last[1] - c[1], last[0] - c[0])
            if "dik" in kinds:
                for ang in (base, base + math.pi):
                    if on_arc(ang):
                        offer(0, c[0] + r * math.cos(ang), c[1] + r * math.sin(ang), "dik", e)
            if "teğet" in kinds and L > r:
                da = math.acos(r / L)
                for ang in (base + da, base - da):
                    if on_arc(ang):
                        offer(0, c[0] + r * math.cos(ang), c[1] + r * math.sin(ang), "teğet", e)
            return
        if "dik" in kinds and not g.boxlike:
            for pts in g.lines:
                for a, b in zip(pts, pts[1:]):
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    L2 = dx * dx + dy * dy
                    if L2 < 1e-18:
                        continue
                    u = ((last[0] - a[0]) * dx + (last[1] - a[1]) * dy) / L2
                    if 0.0 <= u <= 1.0:
                        offer(0, a[0] + u * dx, a[1] + u * dy, "dik", e)

    def point_input(self, p):
        """Araca nokta verir (tık ya da yazılan koordinat). Ertelenmiş dik/teğet: ilk nokta bir nesneye 'dik' ya da 'teğet'
        ile verildiyse, sonraki nokta gelince ilk nokta gerçek dik ayağa / teğet noktasına taşınır. İki nokta da çembere
        teğetse ortak teğet çizilir."""
        tool = self.tool
        if tool is None:
            return
        from . import osnap
        first = tool.last() is None
        hit = self.snap_hit
        rec = None
        if (hit is not None and hit[2] in ("dik", "teğet") and math.dist(hit[:2], p[:2]) < 1e-12
                and getattr(tool, "defers_per", False)):                # yalnız gerçekten o yakalamayla verilen nokta
            rec = getattr(self, "_per_prim", {}).get((round(hit[0], 9), round(hit[1], 9)))
        d = getattr(tool, "_defer_per", None)
        if d is not None:
            tool._defer_per = None
            if rec and rec[0] == "teğet" and d["kind"] == "teğet" and rec[1] != d["prim"]:   # başka bir çember: ortak teğet
                sols = osnap.common_tangents(d["prim"], rec[1])
                if sols:
                    t1, t2 = min(sols, key=lambda s_: math.dist(s_[0], d["pick"]) + math.dist(s_[1], p))
                    tool.pts[-1], p = t1, t2
                else:
                    self.message.emit("Bu iki yay/çemberin ortak teğeti yok; tıklanan noktalar kullanıldı.")
            else:
                q = osnap.resolve_deferred(d["kind"], d["prim"], d["pick"], p)
                if q and tool.pts:
                    tool.pts[-1] = q
                else:
                    self.message.emit(("Dik ayak nesnenin dışında kalıyor" if d["kind"] == "dik" else "Bu noktadan teğet çizilemiyor (nokta çemberin içinde)")
                                      + "; tıklanan nokta kullanıldı.")
            rec = None
        tool.on_point(p)
        if rec is not None and first and self.tool is tool and tool.pts and tool.pts[-1] == p:
            tool._defer_per = {"kind": rec[0], "prim": rec[1], "pick": tuple(p)}
            self.message.emit(f"Ertelenmiş {'dik' if rec[0] == 'dik' else 'teğet'}: sonraki noktayı verin, başlangıç ona göre ayarlanacak.")

    def tool_preview(self, cur):
        """Araç önizlemesi; ertelenmiş dik/teğette başlangıç imlece göre canlı hesaplanmış gösterilir."""
        tool = self.tool
        if tool is None:
            return []
        d = getattr(tool, "_defer_per", None)
        if d is None or not tool.pts:
            return tool.preview(cur)
        from . import osnap
        start = None
        h = self.snap_hit
        rec = getattr(self, "_per_prim", {}).get((round(h[0], 9), round(h[1], 9))) if h and h[2] == "teğet" else None
        if rec and rec[0] == "teğet" and d["kind"] == "teğet" and rec[1] != d["prim"]:
            sols = osnap.common_tangents(d["prim"], rec[1])
            if sols:
                start, cur = min(sols, key=lambda s_: math.dist(s_[0], d["pick"]) + math.dist(s_[1], cur))
        else:
            start = osnap.resolve_deferred(d["kind"], d["prim"], d["pick"], cur)
        if start is None:
            return tool.preview(cur)
        keep = tool.pts[-1]
        tool.pts[-1] = start
        try:
            return tool.preview(cur)
        finally:
            tool.pts[-1] = keep

    def set_snap_override(self, kind):
        """Bir sonraki nokta için tek seferlik yakalama türü (None: kaldır)."""
        self.snap_override = {kind} if kind else None
        if kind:
            self.message.emit(f"Bir sonraki nokta için yakalama: {SNAP_LABELS.get(kind, kind)}")

    # ---- araç / komut ----
    def start_tool(self, name):
        cls = tools.TOOLS.get(name)
        if not cls:
            return False
        self.end_tool(quiet=True)
        self.tool = cls(self)
        self.last_command = name
        self.toolChanged.emit()
        self.tool.begin()
        return True

    def clear_acquired(self):
        self.acq_ext, self.acq_par, self.snap_guide = [], None, None

    def end_tool(self, quiet=False):
        self.snap_override = None
        self.clear_acquired()
        if self.tool:
            self.tool = None
            self.snap_hit = None
            if not quiet:
                self.toolChanged.emit()

    def cancel(self):
        if self.sel_mode is not None:
            self.sel_mode = None
            self.toolChanged.emit()
            return
        if self.tool:
            self.end_tool()
        else:
            self.clear_selection()

    def prompt(self):
        return self.tool.prompt() if self.tool else "Komut:"

    def handle_text(self, text):
        text = text.strip()
        if self.sel_mode is not None:                               # çit/çokgen toplanıyor
            if not text:
                self.finish_sel_mode()
            elif norm_cmd(text) == "U":
                self.sel_mode["pts"] = self.sel_mode["pts"][:-1]
            else:
                p = self.parse_point(text)
                if p is not None:
                    self.sel_mode_point(p)
            return
        if self.tool and self.tool.selecting and norm_cmd(text) in self.SEL_MODES:
            self.begin_sel_mode(norm_cmd(text))
            return
        if self.tool and norm_cmd(text) in SNAP_TOKENS:           # END, MID, PER… yazılınca bir sonraki nokta yakalanır
            self.set_snap_override(SNAP_TOKENS[norm_cmd(text)])
            return
        if self.tool:
            self.tool.on_enter() if not text else self.tool.on_text(text)
            self.snap_override = None
            return
        if not text:
            if self.last_command:
                self.run_command(self.last_command)
            return
        cmd = ALIASES.get(norm_cmd(text))
        if cmd:
            self.run_command(cmd)
        else:
            self.message.emit(f"Bilinmeyen komut: {text}")

    def run_command(self, cmd):
        if cmd in tools.TOOLS:
            self.start_tool(cmd)
        elif cmd == "erase":
            self.erase(list(self.selection))
        elif cmd == "undo":
            self.undo()
        elif cmd == "redo":
            self.redo()
        elif cmd == "fit":
            self.fitRequested.emit()
        elif cmd == "zoomprev":
            self.zoomPrevRequested.emit()
        elif cmd == "pan":
            self.panRequested.emit()
        elif cmd == "dimstyle":
            self.dimSettingsRequested.emit()
        elif cmd == "print":
            self.printRequested.emit()
        elif cmd in ("textstyle", "linetypes", "textedit", "options", "qselect", "layerstate"):
            self.dialogRequested.emit(cmd)
        elif cmd in ("regen", "regenall"):
            self.dialogRequested.emit(cmd)
        elif cmd == "publish":
            self.dialogRequested.emit("publish")
        elif cmd == "script":
            self.dialogRequested.emit("script_run")
        elif cmd == "mleaderstyle":
            self.dialogRequested.emit("mleader_style")
        elif cmd == "blocklib":
            self.dialogRequested.emit("block_library")
        elif cmd == "xrefmgr":
            self.dialogRequested.emit("xref_manager")
        elif cmd in ("osnap", "ortho"):
            setattr(self, cmd, not getattr(self, cmd))
            self.message.emit(f"{'Nesne yakalama' if cmd == 'osnap' else 'Ortho'}: {'AÇIK' if getattr(self, cmd) else 'KAPALI'}")
            self.modesChanged.emit()

    def parse_point(self, text):
        """'x,y' mutlak, '@dx,dy' göreli, '@d<açı' kutupsal, 'd' doğrudan mesafe. Ondalık ayırıcı nokta."""
        t = text.replace(" ", "")
        last = self.tool.last() if self.tool else None
        rel = t.startswith("@")
        t = t.lstrip("@")
        try:
            if "<" in t:
                r, a = t.split("<")
                v = (float(r) * math.cos(math.radians(float(a))), float(r) * math.sin(math.radians(float(a))))
            elif "," in t:
                x, y = t.split(",")
                v = (float(x), float(y))
            else:
                dist = float(t)
                if last is None:
                    return None
                dx, dy = self.cursor[0] - last[0], self.cursor[1] - last[1]
                n = math.hypot(dx, dy)
                if n == 0:
                    return None
                v, rel = (dx / n * dist, dy / n * dist), True
        except ValueError:
            return None
        return (last[0] + v[0], last[1] + v[1]) if rel and last else v

    # ---- varlık oluşturma / silme (geri alınabilir) ----
    def create(self, kind, **kw):
        msp, attr = self.space, props.attribs(self)
        if kind == "line":
            e = msp.add_line(kw["a"], kw["b"], dxfattribs=attr)
        elif kind == "pline":
            e = msp.add_lwpolyline([(x, y) for x, y in kw["pts"]], close=kw.get("close", False), dxfattribs=attr)
        elif kind == "circle":
            e = msp.add_circle(kw["c"], kw["r"], dxfattribs=attr)
        elif kind == "arc":
            e = msp.add_arc(kw["c"], kw["r"], kw["a0"], kw["a1"], dxfattribs=attr)
        elif kind == "ellipse":
            e = msp.add_ellipse(kw["c"] + (0.0,), major_axis=kw["major"] + (0.0,), ratio=kw["ratio"], dxfattribs=attr)
        elif kind == "point":
            e = msp.add_point(kw["p"], dxfattribs=attr)
        elif kind == "hatch":
            e = msp.add_hatch(color=attr.get("color", 256), dxfattribs={k: v for k, v in attr.items() if k != "color"})
            if kw["name"] == "SOLID":
                e.set_solid_fill()
            else:
                e.set_pattern_fill(kw["name"], scale=kw["scale"], angle=kw["angle"])
            for i, ring in enumerate(kw["rings"]):
                e.paths.add_polyline_path([tuple(q) for q in ring], is_closed=True, flags=1 if i == 0 else 16)
        elif kind == "text":
            texttool.ensure_style(self.cad.doc, kw["style"])
            e = msp.add_text(kw["text"], height=kw["h"], rotation=kw.get("rot", 0.0), dxfattribs={**attr, "style": kw["style"]})
            e.set_placement(kw["p"], align=kw["align"])
        elif kind == "mtext":
            texttool.ensure_style(self.cad.doc, kw["style"])
            e = msp.add_mtext(kw["text"], dxfattribs={**attr, "style": kw["style"], "char_height": kw["h"], "width": kw["width"],
                                                       "attachment_point": kw.get("attach", 1), "insert": (kw["p"][0], kw["p"][1], 0)})
        elif kind == "attdef":
            texttool.ensure_style(self.cad.doc, kw["style"])
            e = msp.add_attdef(kw["tag"], kw["p"], text=kw["default"], height=kw["h"], dxfattribs={**attr, "prompt": kw["prompt"], "style": kw["style"]})
        elif kind == "insert":
            sc = kw.get("scale", 1.0)
            e = msp.add_blockref(kw["name"], kw["p"], dxfattribs={**attr, "xscale": sc, "yscale": sc, "zscale": sc,
                                                                  "rotation": kw.get("rot", 0.0)})
            if kw.get("attribs") is not None:
                e.add_auto_attribs(kw["attribs"])
        else:
            raise ValueError(kind)
        self._push(([], [self._ref(e)]))
        self._idx_add(e)
        self._modified([e], [])
        return e

    def add_entities(self, build):
        """build(uzay, öznitelikler) → eklenen nesnelerin listesi; tek geri alınabilir işlem olarak kaydedilir."""
        ents = [e for e in build(self.space, props.attribs(self)) if e is not None]
        if not ents:
            return []
        self._push(([], [self._ref(e) for e in ents]))
        for e in ents:
            self._idx_add(e)
        self._modified(ents, [])
        return ents

    def create_dim(self, builder):
        """builder(msp, öznitelikler, stil, override) → DimStyleOverride; ölçüyü çizer ve geri alınabilir ekler."""
        style, ov = dimension.style_and_override(self)
        dso = builder(self.space, props.attribs(self), style, ov)
        dso.render()
        e = dso.dimension
        self._last_dim = self._ref(e)
        found = assoc.find_refs(self, e, self._snap_ent) if self.assoc_on else []
        if not found:
            self._push(([], [self._ref(e)]))
            self._idx_add(e)
            self._modified([e], [])
            return e
        # kaynak nesnelere kimlik ver (geri alınabilir tek işlemde: eski nesneler → kimlikli kopyalar + ölçü)
        refs, uids, untagged = {}, {}, []
        for r, src in found:
            u = assoc.uid_of(src) or uids.get(id(src))
            if u is None:
                u = uids[id(src)] = assoc.new_uid()
                untagged.append(src)
            r.uid = u
            refs[r.slot] = r
        assoc.set_refs(e, refs)
        old_refs = [self._ref(s) for s in untagged]
        copies = []
        for s in untagged:
            n = s.copy()
            assoc.set_uid(n, uids[id(s)])
            copies.append(n)
        for r in old_refs:
            self._remove(r)
        tagged = []
        for n in copies:
            self.space.add_entity(n)
            self._idx_add(n)
            tagged.append(n)
        self._idx_add(e)
        self._push((old_refs, [self._ref(n) for n in tagged] + [self._ref(e)]))
        self.selection = []
        self._modified(tagged + [e], untagged)
        return e

    def set_props(self, ents, color=None, linetype=None, lineweight=None, ltscale=None, layer=None):
        """Seçili nesnelerin rengini / çizgi tipini / kalınlığını değiştirir (geri alınabilir)."""
        ents = [e for e in ents if e.is_alive]
        if not ents:
            return
        news = [props.apply_to(e, color, linetype, lineweight, ltscale, layer) for e in ents]
        self.replace(ents, news)

    def edit_text(self, e):
        """TEXT/MTEXT düzenleme penceresini açtırır."""
        self.pending = e
        self.dialogRequested.emit("textedit_dialog")

    def last_dim_entity(self):
        r = self._last_dim
        return r.e if r is not None and r.e is not None and r.e.is_alive else None

    def erase(self, ents):
        ents = [e for e in ents if e.is_alive]
        if not ents:
            self.message.emit("Silinecek nesne seçili değil.")
            return
        refs = [self._ref(e) for e in ents]
        for r in refs:
            self._remove(r)
        self._push((refs, []))
        self.clear_selection()
        self._modified([], ents)
        self.message.emit(f"{len(ents)} nesne silindi.")

    def _ref(self, e):
        r = self._refs.get(id(e))
        if r is None or r.e is not e:
            r = self._refs[id(e)] = Ref(e)
        return r

    def _remove(self, ref):
        e = ref.e
        ref.snap = e.copy()
        self._idx_remove(e)
        self._refs.pop(id(e), None)
        self.space.delete_entity(e)
        ref.e = None
        return e

    def _insert(self, ref):
        e = ref.snap.copy()
        self.space.add_entity(e)
        self._idx_add(e)
        ref.e = e
        self._refs[id(e)] = ref
        return e

    def _push(self, op):
        self._undo.append(op)
        self._redo.clear()

    def _modified(self, added, removed):
        self.cad.modified = True
        self.changed.emit(added, removed)

    def _apply(self, op, undo):
        """op = (çıkarılacak ref'ler, eklenecek ref'ler); undo=True ise tersi uygulanır."""
        dels, adds = (op[1], op[0]) if undo else (op[0], op[1])
        removed = [self._remove(r) for r in dels]
        added = [self._insert(r) for r in adds]
        if len(op) > 2 and op[2]:
            op[2][0 if undo else 1]()   # kanca = (geri al, yinele)
        self.selection = []
        self.selectionChanged.emit()
        self._modified(added, removed)

    def replace(self, olds, news, select_new=True, hooks=None):
        """Eski varlıkları kaldırıp yenilerini ekler (taşı/döndür/kırp… hepsi bunu kullanır)."""
        olds = [e for e in olds if e.is_alive]
        news, n_user = list(news), len(news)
        if self.assoc_on:
            eo, en = self._assoc_process(olds, news)           # kimlik temizliği + bağlı ölçülerin yeniden hesabı
            olds, news = olds + eo, news + en
        old_refs = [self._ref(e) for e in olds]
        for r in old_refs:
            self._remove(r)
        new_refs = []
        for n in news:
            self.space.add_entity(n)
            self._idx_add(n)
            new_refs.append(self._ref(n))
        self._push((old_refs, new_refs, hooks))
        self.selection = news[:n_user] if select_new else []
        self.selectionChanged.emit()
        self._modified(list(news), olds)

    # ---- ölçü bağları ----
    def _idx_add(self, e):
        self.index.add(e)
        if self._assoc_tab is not None and e.dxftype() == "DIMENSION":
            for r in assoc.refs_of(e).values():
                self._assoc_tab.setdefault(r.uid, []).append(e)

    def _idx_remove(self, e):
        self.index.remove(e)
        if self._assoc_tab is not None and e.dxftype() == "DIMENSION":
            for r in assoc.refs_of(e).values():
                lst = self._assoc_tab.get(r.uid, [])
                if e in lst:
                    lst.remove(e)

    def _dims_of(self, uids):
        if self._assoc_tab is None:
            tab = {}
            for d in self.space.query("DIMENSION"):
                for r in assoc.refs_of(d).values():
                    tab.setdefault(r.uid, []).append(d)
            self._assoc_tab = tab
        seen, out = set(), []
        for u in uids:
            for d in self._assoc_tab.get(u, []):
                if id(d) not in seen and d.is_alive:
                    seen.add(id(d))
                    out.append(d)
        return out

    def _assoc_process(self, olds, news):
        """Düzenleme (olds → news) öncesi: kopyalardaki kimlikleri temizler, aynı işlemde taşınan ölçülerin bağlarını sınar,
        kaynağı değişen ölçüleri yeniden hesaplar. (eklenecek eski ölçüler, eklenecek yeni ölçüler) döner; news yerinde güncellenir."""
        old_uids = {assoc.uid_of(o) for o in olds} - {None}
        changed = {}
        for n in news:
            u = assoc.uid_of(n)
            if u is None:
                continue
            if u in old_uids and u not in changed:
                changed[u] = n
            else:
                assoc.clear(n)                                  # kopya: kimlik yalnız bir nesnede kalır
        for i, n in enumerate(news):
            if n.dxftype() == "DIMENSION" and n.has_xdata(assoc.APPID):
                news[i] = assoc.validate_moved(n, changed)
        extra_old, extra_new = [], []
        if changed:
            olds_ids = {id(o) for o in olds}
            for d in self._dims_of(changed):
                if id(d) in olds_ids:
                    continue
                nd, refs = assoc.apply_sources(d, changed)
                if nd is None:
                    if any(r.uid in changed for r in assoc.refs_of(d).values()) and \
                            {k: (v.x, v.y) for k, v in refs.items()} != {k: (v.x, v.y) for k, v in assoc.refs_of(d).items()}:
                        nd = d.copy()                          # yalnız bağ koordinatları değişti
                        nd.virtual_block_content = None
                    else:
                        continue
                assoc.set_refs(nd, refs)
                extra_old.append(d)
                extra_new.append(nd)
        return extra_old, extra_new

    @staticmethod
    def transformed(e, matrix):
        n = e.copy()
        if e.dxftype() == "VIEWPORT":                # ezdxf pencereyi dönüştüremez: merkez taşınır, boyut ölçeklenir
            c = matrix.transform(n.dxf.center)
            ux = matrix.transform_direction((1, 0, 0)).magnitude
            uy = matrix.transform_direction((0, 1, 0)).magnitude
            n.dxf.center = c
            n.dxf.width, n.dxf.height = n.dxf.width * ux, n.dxf.height * uy
            return n
        n.transform(matrix)
        return n

    def push_hook(self, undo, redo):
        """Nesne içermeyen geri alınabilir işlem (düzen ekleme/silme gibi): undo() ve redo() çağrılır."""
        self._push(([], [], (undo, redo)))

    def undo(self):
        self.end_tool()
        re_ = getattr(self, "refedit", None)
        if re_ is not None and len(self._undo) <= re_["undo_len"]:
            self.message.emit("Blok düzenlenirken daha geriye alınamaz (önce REFCLOSE).")
            return
        if not self._undo:
            self.message.emit("Geri alınacak işlem yok.")
            return
        op = self._undo.pop()
        self._apply(op, undo=True)
        self._redo.append(op)

    def redo(self):
        self.end_tool()
        if not self._redo:
            self.message.emit("Yinelenecek işlem yok.")
            return
        op = self._redo.pop()
        self._apply(op, undo=False)
        self._undo.append(op)
