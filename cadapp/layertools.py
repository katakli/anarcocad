"""Katman araçları (LAYISO, LAYOFF, LAYFRZ, LAYLCK, LAYMCH, LAYMCUR, LAYCUR, LAYMRG, LAYON, LAYTHW, LAYULK) ve katman durumları (kaydet / geri yükle)."""
import json

from ezdxf.lldxf.types import DXFTag

from . import tools
from .modify import ModifyTool
from .tools import Tool

STATE_DICT = "ANARCOCAD_LAYER_STATES"
PROP_KEYS = ("on", "frozen", "locked", "color", "linetype", "lineweight", "plot")


def snapshot(doc):
    """Tüm katmanların özellikleri: {ad: {...}}."""
    out = {}
    for ly in doc.layers:
        d = ly.dxf
        out[d.name] = {"on": ly.is_on(), "frozen": ly.is_frozen(), "locked": ly.is_locked(), "color": ly.color,
                       "linetype": d.get("linetype", "Continuous"), "lineweight": d.get("lineweight", -3), "plot": bool(d.get("plot", 1))}
    return out


def apply_snapshot(doc, snap, props=PROP_KEYS):
    """Kayıttaki katmanlara özellikleri uygular (olmayan katman atlanır, kayıtta olmayan katmana dokunulmaz)."""
    for name, v in snap.items():
        if name not in doc.layers:
            continue
        ly = doc.layers.get(name)
        if "on" in props and "on" in v:
            ly.on() if v["on"] else ly.off()
        if "frozen" in props and "frozen" in v:
            ly.freeze() if v["frozen"] else ly.thaw()
        if "locked" in props and "locked" in v:
            ly.lock() if v["locked"] else ly.unlock()
        if "color" in props and "color" in v:
            ly.color = v["color"]
        if "linetype" in props and "linetype" in v and v["linetype"] in doc.linetypes:
            ly.dxf.linetype = v["linetype"]
        if "lineweight" in props and "lineweight" in v:
            ly.dxf.lineweight = v["lineweight"]
        if "plot" in props and "plot" in v:
            ly.dxf.plot = int(v["plot"])


# ---- kayıtlı katman durumları (çizimle birlikte DXF/DWG içinde saklanır) ----
def _store(doc):
    return doc.rootdict.get_required_dict(STATE_DICT)


def state_names(doc):
    d = doc.rootdict.get(STATE_DICT)
    return sorted((k for k in d.keys()), key=str.casefold) if d is not None else []


def save_state(doc, name, snap=None):
    snap = snap if snap is not None else snapshot(doc)
    text = json.dumps(snap, ensure_ascii=True, separators=(",", ":"))
    chunks = [text[i:i + 1500] for i in range(0, len(text), 1500)] or [""]
    d = _store(doc)
    if name in d:
        d.discard(name)
    xr = d.add_xrecord(name)
    xr.reset([DXFTag(1, c) for c in chunks])
    return snap


def load_state(doc, name):
    d = doc.rootdict.get(STATE_DICT)
    if d is None or name not in d:
        return None
    xr = d[name]
    try:
        return json.loads("".join(v for c, v in xr.tags if c == 1))
    except Exception:
        return None


def delete_state(doc, name):
    d = doc.rootdict.get(STATE_DICT)
    if d is not None and name in d:
        d.discard(name)
        return True
    return False


def rename_state(doc, old, new):
    snap = load_state(doc, old)
    if snap is None or new in state_names(doc):
        return False
    save_state(doc, new, snap)
    delete_state(doc, old)
    return True


# ---- geri alınabilir katman değişikliği ----
def change_layers(ed, fn, message=None):
    """fn() katmanları değiştirir; işlem geri al/yinele yığınına katman anlık görüntüleriyle girer."""
    doc = ed.cad.doc
    before = snapshot(doc)
    prev_cur = ed.layer
    fn()
    after = snapshot(doc)
    cur_after = ed.layer
    if before == after and prev_cur == cur_after:
        return False

    def undo():
        apply_snapshot(doc, before)
        ed.layer = prev_cur
        ed.layersChanged.emit()

    def redo():
        apply_snapshot(doc, after)
        ed.layer = cur_after
        ed.layersChanged.emit()
    ed.push_hook(undo, redo)
    ed.cad.modified = True
    ed.layersChanged.emit()
    if message:
        ed.message.emit(message)
    return True


def layers_of(ed, ents):
    return sorted({e.dxf.get("layer", "0") for e in ents})


# ---- nesne seçerek çalışan katman araçları ----
class LayerObjTool(ModifyTool):
    ACTION = ""

    def ready(self):
        ed, doc = self.ed, self.ed.cad.doc
        names = layers_of(ed, self.sel)
        if not names:
            ed.end_tool()
            return
        a = self.ACTION
        if a == "iso":
            keep = set(names) | {ed.layer}
            ed._iso_stack = getattr(ed, "_iso_stack", [])
            ed._iso_stack.append(snapshot(doc))
            change_layers(ed, lambda: [doc.layers.get(n).off() for n in list(snapshot(doc)) if n not in keep],
                          f"Katmanlar izole edildi ({', '.join(sorted(keep))} açık). Geri almak için LAYUNISO.")
        elif a == "off":
            change_layers(ed, lambda: [doc.layers.get(n).off() for n in names if n != ed.layer], f"Kapatıldı: {', '.join(n for n in names if n != ed.layer)}")
        elif a == "frz":
            change_layers(ed, lambda: [doc.layers.get(n).freeze() for n in names if n != ed.layer], f"Donduruldu: {', '.join(n for n in names if n != ed.layer)}")
        elif a == "lck":
            change_layers(ed, lambda: [doc.layers.get(n).lock() for n in names], f"Kilitlendi: {', '.join(names)}")
        elif a == "mcur":
            def setcur():
                ed.layer = names[0]
            change_layers(ed, setcur, f"Geçerli katman: {names[0]}")
        elif a == "cur":
            ed.set_props(self.sel, layer=ed.layer)
            ed.layersChanged.emit()
            ed.message.emit(f"{len(self.sel)} nesne “{ed.layer}” katmanına taşındı.")
        ed.end_tool()


def _tool(action, name):
    return type(f"Lay_{action}", (LayerObjTool,), {"ACTION": action, "NAME": name})


class LayerTargetTool(ModifyTool):
    """İki aşamalı: önce kaynak nesneler, sonra hedef nesne (katmanı kullanılır). mch: nesneleri hedef katmana taşı; mrg: kaynak katmanları hedefe birleştir."""
    ACTION = ""

    def stage_prompt(self):
        return f"{self.NAME}  Hedef katmandaki nesneyi tıklayın:"

    def on_point(self, p):
        if self.stage != 1:
            return
        t = self.ed.pick(p, 8.0 / max(self.ed.scale, 1e-12))
        if t is None:
            self.ed.message.emit("Nesne bulunamadı.")
            return
        ed, doc, dest = self.ed, self.ed.cad.doc, t.dxf.get("layer", "0")
        if self.ACTION == "mch":
            ed.set_props(self.sel, layer=dest)
            ed.layersChanged.emit()
            ed.message.emit(f"{len(self.sel)} nesne “{dest}” katmanına taşındı.")
        else:
            srcs = [n for n in layers_of(ed, self.sel) if n != dest and n not in ("0", "Defpoints")]
            movers = [e for e in ed.space if e.dxf.get("layer", "0") in srcs]
            if movers:
                ed.set_props(movers, layer=dest)
            for n in srcs:
                if n != ed.layer:
                    try:
                        doc.layers.remove(n)
                    except Exception:
                        pass
            ed.layersChanged.emit()
            ed.message.emit(f"{', '.join(srcs) or '—'} katman(lar)ı “{dest}” ile birleştirildi ({len(movers)} nesne).")
        ed.end_tool()


class Lay_mch(LayerTargetTool):
    ACTION, NAME = "mch", "KATMANA TAŞI (LAYMCH)"


class Lay_mrg(LayerTargetTool):
    ACTION, NAME = "mrg", "KATMAN BİRLEŞTİR (LAYMRG)"


class _GlobalLayerTool(Tool):
    """Nesne istemeyen katman komutları: tümünü aç, çöz, kilit aç, izole etmeyi geri al, önceki durum."""
    ACTION = ""

    def begin(self):
        ed, doc = self.ed, self.ed.cad.doc
        a = self.ACTION
        if a == "on":
            change_layers(ed, lambda: [ly.on() for ly in doc.layers], "Tüm katmanlar açıldı.")
        elif a == "thw":
            change_layers(ed, lambda: [ly.thaw() for ly in doc.layers], "Tüm katmanlar çözüldü (donma kaldırıldı).")
        elif a == "ulk":
            change_layers(ed, lambda: [ly.unlock() for ly in doc.layers], "Tüm katmanların kilidi açıldı.")
        elif a == "uniso":
            st = getattr(ed, "_iso_stack", [])
            if not st:
                ed.message.emit("Geri alınacak izole etme yok.")
            else:
                snap = st.pop()
                change_layers(ed, lambda: apply_snapshot(doc, snap, ("on", "frozen")), "Katman izole etme geri alındı.")
        ed.end_tool()


def _global(action):
    return type(f"LayG_{action}", (_GlobalLayerTool,), {"ACTION": action})


tools.TOOLS.update({
    "layiso": _tool("iso", "KATMAN İZOLE (LAYISO)"), "layoff": _tool("off", "KATMAN KAPAT (LAYOFF)"), "layfrz": _tool("frz", "KATMAN DONDUR (LAYFRZ)"),
    "laylck": _tool("lck", "KATMAN KİLİTLE (LAYLCK)"), "laymcur": _tool("mcur", "GEÇERLİ KATMAN YAP (LAYMCUR)"), "laycur": _tool("cur", "GEÇERLİ KATMANA TAŞI (LAYCUR)"),
    "laymch": Lay_mch, "laymrg": Lay_mrg,
    "layon": _global("on"), "laythw": _global("thw"), "layulk": _global("ulk"), "layuniso": _global("uniso"),
})


# ---- katman durumu penceresi ----
def state_dialog(parent, ed):
    from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QMessageBox, QPushButton, QVBoxLayout)
    doc = ed.cad.doc
    dlg = QDialog(parent)
    dlg.setWindowTitle("Katman durumları")
    dlg.resize(420, 420)
    lay = QVBoxLayout(dlg)
    lay.addWidget(QLabel("Kayıtlı katman durumları (çizimle birlikte saklanır):"))
    lst = QListWidget()
    lay.addWidget(lst)
    cb_vis = QCheckBox("Geri yüklerken açık/kapalı, donmuş, kilit durumunu uygula"); cb_vis.setChecked(True)
    cb_look = QCheckBox("Geri yüklerken renk, çizgi tipi, kalınlık, yazdırma durumunu da uygula"); cb_look.setChecked(True)
    lay.addWidget(cb_vis); lay.addWidget(cb_look)

    def fill():
        lst.clear()
        lst.addItems(state_names(doc))
    fill()
    row = QHBoxLayout(); lay.addLayout(row)
    b_save, b_rest, b_ren, b_del, b_close = (QPushButton(t) for t in ("Yeni kaydet…", "Geri yükle", "Yeniden adlandır…", "Sil", "Kapat"))
    for b in (b_save, b_rest, b_ren, b_del, b_close):
        row.addWidget(b)

    def do_save():
        name, ok = QInputDialog.getText(dlg, "Katman durumu", "Durum adı:")
        name = name.strip()
        if ok and name:
            if name in state_names(doc) and QMessageBox.question(dlg, "Katman durumu", f"“{name}” var; üzerine yazılsın mı?") != QMessageBox.Yes:
                return
            save_state(doc, name)
            ed.cad.modified = True
            ed.message.emit(f"Katman durumu kaydedildi: {name}")
            fill()

    def do_restore():
        it = lst.currentItem()
        if not it:
            return
        snap = load_state(doc, it.text())
        if snap is None:
            return
        props = (("on", "frozen", "locked") if cb_vis.isChecked() else ()) + (("color", "linetype", "lineweight", "plot") if cb_look.isChecked() else ())
        change_layers(ed, lambda: apply_snapshot(doc, snap, props), f"Katman durumu geri yüklendi: {it.text()}")
        dlg.accept()

    def do_rename():
        it = lst.currentItem()
        if not it:
            return
        new, ok = QInputDialog.getText(dlg, "Yeniden adlandır", "Yeni ad:", text=it.text())
        if ok and new.strip() and not rename_state(doc, it.text(), new.strip()):
            QMessageBox.information(dlg, "Katman durumu", "Bu ad kullanılıyor ya da geçersiz.")
        ed.cad.modified = True
        fill()

    def do_delete():
        it = lst.currentItem()
        if it and delete_state(doc, it.text()):
            ed.cad.modified = True
            fill()
    b_save.clicked.connect(do_save); b_rest.clicked.connect(do_restore); b_ren.clicked.connect(do_rename)
    b_del.clicked.connect(do_delete); b_close.clicked.connect(dlg.reject)
    lst.itemDoubleClicked.connect(lambda _i: do_restore())
    dlg.exec()
