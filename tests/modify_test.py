"""Değiştirme araçlarının başsız testi (komut satırı + nokta girişi ile)."""
import os, sys, math
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile; os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="cadcfg_")   # gerçek ayarlara (imleç, son dosyalar) dokunma
from PySide6.QtWidgets import QApplication
from cadapp.main_window import MainWindow
app = QApplication([]); w = MainWindow(); w.resize(1200, 800); w.show(); app.processEvents()
ed, v, msp = w.editor, w.view, w.cad.msp
log = []
ed.message.connect(log.append)
def say(*ts):
    for t in ts: w._submitted(t)
def ents(): return list(msp)
def n(): return len(msp)
def clear():
    ed.end_tool()
    ed.set_selection(ents()); ed.erase(list(ed.selection)); ed._undo.clear(); log.clear()
def r2(v): return (round(v.x,3), round(v.y,3))
def pts(e):
    t=e.dxftype()
    if t=="LINE": return [r2(e.dxf.start), r2(e.dxf.end)]
    if t=="LWPOLYLINE": return [(round(x,3),round(y,3)) for x,y,*_ in e.get_points("xyseb")]
    if t in("CIRCLE","ARC"): return [r2(e.dxf.center), round(e.dxf.radius,3)] + ([round(e.dxf.start_angle,2), round(e.dxf.end_angle,2)] if t=="ARC" else [])
    return []
fails = 0
def ok(c, m):
    global fails
    fails += (not c); print(("TAMAM  " if c else "HATA   ") + m, "" if c else f"| mesajlar: {log[-2:]}")
def sel_all(): ed.set_selection(ents())
def scene_items(): return len(v.scene().items())

# --- taşı
clear(); ed.create("line", a=(0,0), b=(100,0)); sel_all()
say("m", "0,0", "10,20"); ok(pts(ents()[0]) == [(10,20),(110,20)], f"taşı {pts(ents()[0])}")
ed.undo(); ok(pts(ents()[0]) == [(0,0),(100,0)], "taşı geri al")
ed.redo(); ok(pts(ents()[0]) == [(10,20),(110,20)], "taşı yinele")
# --- kopyala
clear(); ed.create("circle", c=(0,0), r=5); sel_all()
say("co", "0,0", "50,0", "100,0", ""); ok(n()==3, f"kopyala 2 kopya → {n()} nesne")
# --- döndür
clear(); ed.create("line", a=(10,0), b=(20,0)); sel_all()
say("ro", "0,0", "90"); p=pts(ents()[0]); ok(abs(p[0][1]-10)<1e-2 and abs(p[0][0])<1e-2, f"döndür 90° {p}")
# --- ölçekle
clear(); ed.create("circle", c=(10,0), r=5); sel_all()
say("sc", "0,0", "2"); p=pts(ents()[0]); ok(p[0]==(20,0) and p[1]==10, f"ölçekle x2 {p}")
# --- aynala
clear(); ed.create("line", a=(10,10), b=(20,10)); sel_all()
say("mi", "0,0", "100,0", ""); ok(n()==2 and pts(ents()[1])==[(10,-10),(20,-10)], f"aynala (kaynak kalır) {[pts(e) for e in ents()]}")
ed.undo(); ok(n()==1, "aynala geri al")
sel_all(); say("mi", "0,0", "100,0", "e"); ok(n()==1 and pts(ents()[0])==[(10,-10),(20,-10)], "aynala + kaynağı sil")
# --- ötele
clear(); ed.create("line", a=(0,0), b=(100,0))
say("o", "10", "50,0"); say("50,5"); ok(n()==2, f"ötele çizgi {n()}")  # 50,0 nesne seç, 50,5 taraf
print("   ", [pts(e) for e in ents()])
clear(); ed.create("circle", c=(0,0), r=50); say("o", "10", "50,0", "100,0"); ok(sorted(pts(e)[1] for e in ents())==[50,60], f"ötele daire dış {[pts(e) for e in ents()]}")
clear(); ed.create("pline", pts=[(0,0),(100,0),(100,100),(0,100)], close=True); say("o", "10", "50,0", "50,50")
print("   iç ötele:", [pts(e) for e in ents()][-1])
ok(n()==2 and all(abs(x-10)<1e-6 or abs(x-90)<1e-6 for x,_ in pts(ents()[-1])), "ötele kapalı polilin içeri")
# --- kırp
clear(); ed.create("line", a=(0,0), b=(100,0)); ed.create("line", a=(40,-10), b=(40,10)); ed.create("line", a=(70,-10), b=(70,10))
say("tr", ""); say("55,0"); L=[pts(e) for e in ents()]
ok(n()==4 and [(0,0),(40,0)] in L and [(70,0),(100,0)] in L, f"kırp çizgi arası {L}")
clear(); ed.create("circle", c=(0,0), r=50); ed.create("line", a=(-100,0), b=(100,0))
say("tr", ""); say("0,50"); L=[pts(e) for e in ents() if e.dxftype()=="ARC"]
ok(len(L)==1, f"kırp daire→yay {L}")
clear(); ed.create("pline", pts=[(0,0),(100,0),(100,100)], close=False); ed.create("line", a=(50,-10), b=(50,10))
say("tr", ""); say("80,0"); L=[pts(e) for e in ents() if e.dxftype()=="LWPOLYLINE"]
ok(L==[[(0,0),(50,0)]], f"kırp polilin {L}")
# --- uzat
clear(); ed.create("line", a=(0,0), b=(50,0)); ed.create("line", a=(100,-50), b=(100,50))
say("ex", ""); say("48,0"); L=[pts(e) for e in ents()]
ok([(0,0),(100,0)] in L, f"uzat {L}")
# --- parçala
clear(); ed.create("pline", pts=[(0,0),(10,0),(10,10)], close=True); sel_all(); say("x")
ok(n()==3 and all(e.dxftype()=="LINE" for e in ents()), f"parçala polilin → {[e.dxftype() for e in ents()]}")
ed.undo(); ok(n()==1 and ents()[0].dxftype()=="LWPOLYLINE", "parçala geri al")
# --- gerdir
clear(); ed.create("pline", pts=[(0,0),(100,0),(100,100),(0,100)], close=True)
say("s", "80,-10", "120,110", "100,50", "130,50"); L=pts(ents()[0])
ok(L==[(0,0),(130,0),(130,100),(0,100)], f"gerdir {L}")
# --- blok + insert
clear(); ed.create("line", a=(0,0), b=(10,0)); ed.create("circle", c=(5,5), r=3); sel_all()
say("b", "0,0", "KAPI"); ok(n()==0 and "KAPI" in w.cad.doc.blocks, f"blok oluştur (nesne:{n()}, blok var:{'KAPI' in w.cad.doc.blocks})")
say("i", "KAPI", "100,100", ""); ok(n()==1 and ents()[0].dxftype()=="INSERT", "blok ekle")
ed.undo(); ed.undo(); ok(n()==2 and "KAPI" not in w.cad.doc.blocks, f"blok geri al (nesne:{n()}, blok:{'KAPI' in w.cad.doc.blocks})")
ed.redo(); ok(n()==0 and "KAPI" in w.cad.doc.blocks, "blok yinele")
say("i", "KAPI", "0,0", "50,0", ""); sel_all(); say("x"); ok(n()==4, f"insert parçala → {[e.dxftype() for e in ents()]}")
# --- sahne öğeleri senkron mu?
clear(); ed.create("line", a=(0,0), b=(10,0)); a=scene_items(); ed.erase(ents()); b=scene_items(); ed.undo(); c=scene_items()
ok(a==c and b<a, f"sahne öğesi senkron: ekle={a} sil={b} geri={c}")
# --- kayıt/yeniden okuma
import tempfile, ezdxf
clear(); ed.create("circle", c=(0,0), r=5); ed.create("pline", pts=[(0,0),(5,5)]); 
fn=tempfile.mktemp(suffix=".dxf"); w.cad.save_dxf(fn); d2=ezdxf.readfile(fn); ok(len(d2.modelspace())==2, "dxf kaydet + oku")
print("\nBAŞARISIZ:", fails)

# --- osnap: kesişim ve yakın
clear(); ed.create("line", a=(0,0), b=(100,100)); ed.create("line", a=(0,40), b=(100,0)); ed.index.built or ed.ensure_index()
ed.start_tool("line"); ed.snap_hit=None
p = ed.snap((28, 29), 5); ok(ed.snap_hit and ed.snap_hit[2]=="kesişim" and abs(p[0]-28.5714)<1e-3, f"osnap kesişim → {ed.snap_hit}")
p = ed.snap((0.5, 0.5), 5); ok(ed.snap_hit and ed.snap_hit[2]=="uç", f"osnap uç → {ed.snap_hit}")
p = ed.snap((60, 90), 5); ok(ed.snap_hit is None, "osnap: uzakta yakalama yok")
ed.snap_kinds.add("yakın"); p = ed.snap((70, 72), 5); ok(ed.snap_hit and ed.snap_hit[2]=="yakın", f"osnap yakın → {ed.snap_hit}")
ed.snap_kinds.discard("yakın"); ed.osnap=False; p=ed.snap((28,29),5); ok(p==(28,29), "osnap kapalıyken ham nokta"); ed.osnap=True
ed.end_tool()
print("\nBAŞARISIZ (toplam):", fails)
