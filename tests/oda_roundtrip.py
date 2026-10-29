"""ODA File Converter ile DXF -> DWG -> DXF gidiş-dönüş testi.
Kullanım: python oda_roundtrip.py <ODAFileConverter.AppImage> <çalışma_klasörü>
"""
import os, subprocess, sys, shutil
from collections import Counter
import ezdxf
from ezdxf import recover

ODA, WORK = sys.argv[1], sys.argv[2]


def make_test(path):
    doc = ezdxf.new("R2018", setup=True)
    doc.layers.add("DUVAR", color=1)
    doc.layers.add("KOLON", color=5)
    doc.layers.add("OLCU", color=3)
    doc.layers.add("YAZI", color=7)
    msp = doc.modelspace()
    # duvarlar
    msp.add_lwpolyline([(0, 0), (6000, 0), (6000, 4000), (0, 4000)], close=True, dxfattribs={"layer": "DUVAR", "const_width": 200})
    msp.add_lwpolyline([(7000, 0), (9000, 0, 0, 0, 0.5), (9000, 2000), (7000, 2000)], format="xyseb", dxfattribs={"layer": "DUVAR"})
    msp.add_line((0, 2000), (6000, 2000), dxfattribs={"layer": "DUVAR", "linetype": "DASHED"})
    msp.add_circle((3000, 1000), 250, dxfattribs={"layer": "KOLON"})
    msp.add_arc((6000, 4000), 800, 90, 180, dxfattribs={"layer": "DUVAR"})
    msp.add_ellipse((3000, 3000), major_axis=(500, 0), ratio=0.5)
    msp.add_spline([(0, 5000), (1000, 5500), (2000, 4800), (3000, 5200)])
    msp.add_point((100, 100))
    # yazı
    msp.add_text("Salon 24.00 m2", height=150, dxfattribs={"layer": "YAZI", "insert": (2000, 3500), "rotation": 15})
    msp.add_mtext("Kolon: 40x40\\PBeton: C30/37", dxfattribs={"layer": "YAZI", "insert": (500, 3700), "char_height": 120})
    # hatch
    h = msp.add_hatch(color=2, dxfattribs={"layer": "KOLON"})
    h.set_pattern_fill("ANSI31", scale=50)
    h.paths.add_polyline_path([(5000, 500), (5500, 500), (5500, 1000), (5000, 1000)], is_closed=True)
    # blok + nitelik
    blk = doc.blocks.new("KAPI")
    blk.add_line((0, 0), (900, 0))
    blk.add_arc((0, 0), 900, 0, 90)
    blk.add_attdef("TIP", (100, 100), height=80)
    ins = msp.add_blockref("KAPI", (1000, 0), dxfattribs={"layer": "DUVAR", "rotation": 0})
    ins.add_auto_attribs({"TIP": "K1"})
    msp.add_blockref("KAPI", (4000, 4000), dxfattribs={"rotation": 180, "xscale": 1.2, "yscale": 1.2})
    # ölçü
    dim = msp.add_linear_dim(base=(0, -500), p1=(0, 0), p2=(6000, 0), dxfattribs={"layer": "OLCU"})
    dim.render()
    msp.add_aligned_dim(p1=(6000, 0), p2=(6000, 4000), distance=500, dxfattribs={"layer": "OLCU"}).render()
    doc.saveas(path)


def summarize(path):
    doc, auditor = recover.readfile(path)
    msp = doc.modelspace()
    return {
        "entities": Counter(e.dxftype() for e in msp),
        "layers": sorted(l.dxf.name for l in doc.layers if not l.dxf.name.startswith("*")),
        "blocks": sorted(b.name for b in doc.blocks if not b.name.startswith("*") and not b.name.startswith("_")),
        "errors": len(auditor.errors), "fixes": len(auditor.fixes),
        "version": doc.dxfversion,
    }


def oda(src_dir, out_dir, version, fmt):
    os.makedirs(out_dir, exist_ok=True)
    env = dict(os.environ, QT_QPA_PLATFORM="xcb")
    r = subprocess.run([ODA, "--appimage-extract-and-run", src_dir, out_dir, version, fmt, "0", "1"],
                       capture_output=True, text=True, env=env, timeout=180)
    return r


if __name__ == "__main__":
    for d in ("a", "b", "c"):
        shutil.rmtree(f"{WORK}/{d}", ignore_errors=True)
    os.makedirs(f"{WORK}/a")
    make_test(f"{WORK}/a/plan.dxf")
    r1 = oda(f"{WORK}/a", f"{WORK}/b", "ACAD2018", "DWG")
    print("DXF->DWG:", r1.returncode, r1.stdout[-300:], r1.stderr[-500:])
    print(os.listdir(f"{WORK}/b") if os.path.isdir(f"{WORK}/b") else "çıktı yok")
    r2 = oda(f"{WORK}/b", f"{WORK}/c", "ACAD2018", "DXF")
    print("DWG->DXF:", r2.returncode, r2.stdout[-300:], r2.stderr[-500:])
    print(os.listdir(f"{WORK}/c") if os.path.isdir(f"{WORK}/c") else "çıktı yok")
    s0, s1 = summarize(f"{WORK}/a/plan.dxf"), summarize(f"{WORK}/c/plan.dxf")
    for k in s0:
        ok = "TAMAM" if s0[k] == s1[k] else "FARK"
        print(f"[{ok}] {k}\n   önce : {s0[k]}\n   sonra: {s1[k]}")
