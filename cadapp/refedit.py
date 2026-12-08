"""Blok yerinde düzenleme (REFEDIT / REFCLOSE).

REFEDIT: bir blok seçilir; blok içeriği eklendiği yerde (ölçek/dönüş uygulanmış) geçici nesneler olarak çizime konur,
asıl blok gizlenir, çizimin geri kalanı düzenleme süresince seçilemez. Bu sırada eklenen her nesne de bloğa girer.
REFCLOSE: K (kaydet) blok tanımını yeni içerikle değiştirir (aynı bloğun tüm yerleştirmeleri güncellenir),
V (vazgeç) hiçbir şey değiştirmez. Düzenleme sırasındaki işlemler kapanışta geri al yığınından çıkarılır."""
from ezdxf.math import Matrix44

from . import tools
from .tools import Tool


def active(ed):
    return getattr(ed, "refedit", None)


def start(ed, ins):
    """ins bloğunu yerinde düzenlemeye açar. (başarılı mı, ileti)."""
    if active(ed):
        return False, "Zaten bir blok düzenleniyor (önce REFCLOSE)."
    if ins.dxftype() != "INSERT":
        return False, "Bir blok seçin."
    doc = ed.cad.doc
    blk = doc.blocks.get(ins.dxf.name)
    if blk is None or blk.block.is_xref:
        return False, "Dış referanslar yerinde düzenlenemez (XR ile açın)."
    if ins.dxf.name.startswith("*"):
        from .blockname import original_of
        org = original_of(doc, ins.dxf.name)
        if org:
            return False, (f"Bu, “{org}” dinamik bloğunun parametreleri uygulanmış bir kopyası; yerinde düzenlenemez "
                           f"(asıl tanımı değiştirmek bu kopyaları güncellemez).")
        return False, "Anonim bloklar (ölçü, tarama, tablo kopyası) düzenlenemez."
    m = ins.matrix44()
    base = blk.block.dxf.get("base_point", (0, 0, 0))
    m = Matrix44.chain(Matrix44.translate(-base[0], -base[1], -base[2] if len(base) > 2 else 0), m)
    copies = []
    try:
        for e in blk:
            if e.dxftype() == "ATTDEF":
                c = e.copy()
            else:
                c = e.copy()
            c.transform(m)
            copies.append(c)
    except Exception as ex:
        return False, f"Bu blok yerinde açılamadı (eşit olmayan ölçek olabilir): {ex}"
    ed.refedit = {"insert": ins, "name": ins.dxf.name, "matrix": m, "undo_len": len(ed._undo), "base_len": len(ed._undo),
                  "outside": {id(e) for e in ed.space}, "selection": []}
    ins.dxf.invisible = 1                                     # asıl blok düzenleme boyunca görünmez
    ed.index.remove(ins)
    added = ed.add_entities(lambda sp, at: [sp.add_entity(c) or c for c in copies])
    ed.refedit["undo_len"] = len(ed._undo)                   # geçici nesnelerin eklenmesi de geri alınamasın
    ed.set_selection(added)
    ed.layersChanged.emit()
    return True, f"“{ins.dxf.name}” bloğu düzenleniyor ({len(added)} nesne). Bitince REFCLOSE (K: kaydet, V: vazgeç)."


def working_set(ed):
    st = active(ed)
    return [e for e in ed.space if e.is_alive and id(e) not in st["outside"]]


def close(ed, save):
    """Düzenlemeyi kapatır. (başarılı mı, ileti)."""
    st = active(ed)
    if not st:
        return False, "Düzenlenen blok yok."
    doc = ed.cad.doc
    work = working_set(ed)
    inv = st["matrix"].copy()
    inv.inverse()
    if save:
        news = []
        try:
            for e in work:
                c = e.copy()
                c.transform(inv)
                news.append(c)
        except Exception as ex:
            return False, f"Kaydedilemedi: {ex}"
        blk = doc.blocks.get(st["name"])
        for e in list(blk):
            blk.delete_entity(e)
        for c in news:
            blk.add_entity(c)
    for e in work:                                            # geçici nesneleri sil (geri al yığınına girmeden)
        ed.index.remove(e)
        ed._refs.pop(id(e), None)
        ed.space.delete_entity(e)
    ins = st["insert"]
    if ins.is_alive:
        ins.dxf.discard("invisible")
    del ed._undo[st["base_len"]:]                             # düzenleme sırasındaki işlemler (geçici kopyalar dahil) geri alınamaz
    ed._redo.clear()
    ed.refedit = None
    ed.selection = []
    ed.index.built = False                                    # aynı bloğun diğer yerleştirmelerinin geometrisi değişti
    ed.cad.modified = True
    ed.selectionChanged.emit()
    ed.layersChanged.emit()
    return True, (f"“{st['name']}” bloğu kaydedildi ({len(work)} nesne); tüm yerleştirmeler güncellendi." if save
                  else f"“{st['name']}” bloğundaki değişikliklerden vazgeçildi.")


class RefeditTool(Tool):
    selecting = False
    NAME = "BLOK DÜZENLE"

    def begin(self):
        sel = [e for e in self.ed.selection if e.dxftype() == "INSERT"]
        if len(sel) == 1:
            ok, msg = start(self.ed, sel[0])
            self.ed.message.emit(msg)
            self.ed.end_tool()

    def prompt(self):
        return "REFEDIT  Düzenlenecek bloğu tıklayın:"

    def on_point(self, p):
        e = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
        if e is None or e.dxftype() != "INSERT":
            self.ed.message.emit("Bir blok tıklayın.")
            return
        ok, msg = start(self.ed, e)
        self.ed.message.emit(msg)
        self.ed.end_tool()


class RefcloseTool(Tool):
    text_input = False
    NAME = "BLOK DÜZENLEMEYİ KAPAT"

    def begin(self):
        if not active(self.ed):
            self.ed.message.emit("Düzenlenen blok yok.")
            self.ed.end_tool()

    def prompt(self):
        return "REFCLOSE  [K]aydet / [V]azgeç <K>:"

    def on_text(self, text):
        t = text.strip().upper()
        if t in ("K", "KAYDET", "S", "SAVE"):
            self._go(True)
        elif t in ("V", "VAZGEC", "VAZGEÇ", "D", "DISCARD"):
            self._go(False)
        else:
            self.ed.message.emit("K ya da V yazın.")

    def on_enter(self):
        self._go(True)

    def _go(self, save):
        self.ed.end_tool()
        ok, msg = close(self.ed, save)
        self.ed.message.emit(msg)


tools.TOOLS.update({"refedit": RefeditTool, "refclose": RefcloseTool})
