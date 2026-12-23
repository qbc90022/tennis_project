from review import *
import tempfile,shutil
def fail(*args):raise AssertionError(args)
messagebox.showerror=fail
r=tk.Tk()
r.withdraw()
a=Review(r)
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)
    for f in (HOME/'sample').iterdir():
        if f.name=='shots.json' or f.name.endswith(('_raw.mp4','_points.csv','.npy')):shutil.copy(f,path)
    a.load(path)
    for i in range(5):
        a.open(i)
        a.go(a.end)
        a.step(-1)
        assert a.pos==a.end-1
        a.tree.selection_set('15')
        a.zoom.set(True)
        a.draw()
    a.open(0)
    a.go(11)
    a.setstart(3)
    assert a.starts[3:]==[11,12]
    a.undo()
    assert a.starts[3]==10
    a.setstart(3)
    a.confirm()
    a.load(path)
    assert a.starts[3]==11 and a.edits['1']['confirmed']
    a.export()
    assert len((path/'reviewed.csv').read_text(encoding='utf-8-sig').splitlines())==26
    a.play()
    r.after(300,r.quit)
    r.mainloop()
    assert a.pos>0
    a.close()
print('PASS')
