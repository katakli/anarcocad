"""Etkin blok adı: dinamik blok kopyaları çizimde *U… adlı anonim bloklara başvurur. Asıl blok adı, anonim blok kaydının
'AcDbBlockRepBTag' XDATA'sındaki tanıtıcıdan (1005) bulunur. Bulunamazsa INSERT'ün kendi adı döner."""


def effective_name(e):
    name = e.dxf.get("name", "")
    if not name.startswith("*") or e.doc is None:
        return name
    return original_of(e.doc, name) or name


def original_of(doc, block_name):
    """*U… blok adı için asıl dinamik blok adı (yoksa None)."""
    blk = doc.blocks.get(block_name)
    if blk is None:
        return None
    br = blk.block_record
    try:
        if br.has_xdata("AcDbBlockRepBTag"):
            for code, v in br.get_xdata("AcDbBlockRepBTag"):
                if code == 1005:
                    o = doc.entitydb.get(v)
                    if o is not None and o.dxftype() == "BLOCK_RECORD":
                        return o.dxf.name
    except Exception:
        pass
    return None


def is_dynamic_copy(e):
    n = e.dxf.get("name", "")
    return n.startswith("*") and e.doc is not None and original_of(e.doc, n) is not None
