"""Local frame review. All persisted indices refer to the original video."""
import csv,json,sys,subprocess,queue,threading,time,os
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import cv2,numpy as np
from PIL import Image,ImageTk

HOME=Path(__file__).resolve().parent
PH='啟動 拉拍 出拍 擊球 收拍'.split()
COL=['#8dd5ea','#bba7ff','#ffbd73','#f8ed68','#74e3bc']
BG='#101922'
PANEL='#1b2936'
FG='#eef6fb'
MINT='#74e3bc'
LINKS=[(11,12),(11,23),(12,24),(23,24)]+[(i+s,j+s) for s in (0,1) for i,j in [(11,13),(13,15),(15,17),(15,19),(15,21),(23,25),(25,27),(27,29),(29,31)]]
def save_json(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    os.replace(tmp,path)

def ranges(starts,end):
    return {name:None if a is None else [a,next((x for x in starts[i+1:] if x is not None),end+1)-1]
            for i,(name,a) in enumerate(zip(PH,starts))}

def label(parent,text='',size=11,color=FG):
    return tk.Label(parent,text=text,bg=parent['bg'],fg=color,font=('Microsoft JhengHei UI',size,'bold'),anchor='w')
def btn(parent,text,cmd,bg='#2a4052',fg=FG):
    return tk.Button(parent,text=text,command=cmd,bg=bg,fg=fg,activebackground='#b8f6df',
        activeforeground=BG,relief='flat',bd=0,padx=9,pady=5,cursor='hand2',takefocus=False)
def box(parent,side='top',fill='x',expand=False,bg=BG):
    f=tk.Frame(parent,bg=bg)
    f.pack(side=side,fill=fill,expand=expand)
    return f

class Review:
    def __init__(self,r):
        self.r=r
        r.title('StrokeClips   /   逐球標註工作台')
        r.configure(bg=BG)
        r.geometry(f'{min(1440,r.winfo_screenwidth()-30)}x{min(900,r.winfo_screenheight()-85)}')
        r.option_add('*Font',('Microsoft JhengHei UI',10))
        self.cap=None
        self.timer=None
        self.busy=False
        self.hist={}
        top=box(r)
        label(top,'  STROKE  /  CLIPS    ',15,MINT).pack(side='left',pady=10)
        self.mode=ttk.Combobox(top,values=['全場轉播','單人全身'],width=9,state='readonly')
        self.mode.current(0)
        self.mode.pack(side='left')
        for t,fn in [('選影片並辨識',self.run),('開啟結果',self.choose),('範例',lambda:self.load(HOME/'sample')),('匯出 CSV',self.export)]:
            btn(top,t,fn,MINT if t.startswith('選') else PANEL,BG if t.startswith('選') else FG).pack(side='left',padx=4)
        self.title=label(top,'',10)
        self.title.pack(side='left',padx=8)
        self.status=label(r,'  左右鍵逐幀  ·  空白鍵播放  ·  上下鍵換球  ·  1–5 設定起點  ·  Ctrl+Z 復原',10,MINT)
        self.status.pack(side='bottom',fill='x',pady=6)
        body=box(r,fill='both',expand=True)
        left=box(body,'left','y',bg=PANEL)
        self.total=label(left,'  逐球清單')
        self.total.pack(pady=9)
        self.list=tk.Listbox(left,width=18,bg=PANEL,fg=FG,bd=0,highlightthickness=0,selectbackground=MINT,
            selectforeground=BG,activestyle='none',exportselection=False,font=('Microsoft JhengHei UI',11),height=6)
        self.list.pack(fill='both',expand=True)
        self.list.bind('<<ListboxSelect>>',self.pick)
        right=box(body,'right','y',bg=PANEL)
        label(right,'  五階段  /  原片幀號',12).pack(pady=6,anchor='w')
        label(right,'  點區間跳轉，按「設為起點」修改',9,'#adc4d5').pack()
        self.jump=[]
        for i,n in enumerate(PH):
            row=box(right,bg=PANEL)
            b=btn(row,n,lambda i=i:self.go(self.starts[i]),COL[i],BG)
            b.config(width=14)
            b.pack(side='left',pady=3,padx=4)
            self.jump.append(b)
            btn(row,'設為起點',lambda i=i:self.setstart(i)).pack(side='left',padx=3)
        row=box(right,bg=PANEL)
        for t,fn in [('復原',self.undo),('還原模型',self.reset),('儲存此球',self.confirm)]:
            btn(row,t,fn).pack(side='left',padx=2,pady=5)
        self.note=label(right,'',9,MINT)
        self.note.pack(anchor='w',padx=5)
        label(right,'  關節點  /  原片像素',11).pack(pady=6,anchor='w')
        treebox=box(right,fill='both',expand=True,bg=PANEL)
        self.tree=ttk.Treeview(treebox,columns=('點位','X','Y','可見度'),show='headings',height=4,selectmode='browse')
        for c,w in zip(self.tree['columns'],[106,47,47,54]):
            self.tree.heading(c,text=c)
            self.tree.column(c,width=w,anchor='center',stretch=False)
        bar=ttk.Scrollbar(treebox,command=self.tree.yview)
        bar.pack(side='right',fill='y')
        self.tree.config(yscrollcommand=bar.set)
        self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',lambda e:self.draw())
        mid=box(body,'left','both',True)
        controls=box(mid,'bottom')
        for t,fn in [('上一球',lambda:self.change(-1)),('◀ 幀',lambda:self.step(-1)),('播放',self.play),('幀 ▶',lambda:self.step(1)),('下一球',lambda:self.change(1))]:
            b=btn(controls,t,fn)
            b.pack(side='left',padx=2)
            if t=='播放':self.playbtn=b
        self.speed=ttk.Combobox(controls,values=['0.25','0.5','1','2'],state='readonly',width=5)
        self.speed.current(1)
        self.speed.pack(side='left',padx=3)
        label(controls,'×').pack(side='left')
        self.loop=tk.BooleanVar(value=True)
        self.overlay=tk.BooleanVar(value=True)
        self.zoom=tk.BooleanVar()
        for title,var in [('循環',self.loop),('骨架',self.overlay),('放大',self.zoom)]:
            tk.Checkbutton(controls,text=title,variable=var,command=self.draw,bg=BG,fg=FG,selectcolor=PANEL,activebackground=BG,activeforeground=MINT).pack(side='left')
        self.line=tk.Canvas(mid,height=44,bg=BG,highlightthickness=0)
        self.line.pack(side='bottom',fill='x',padx=6)
        for ev in ['<Button-1>','<B1-Motion>']:self.line.bind(ev,self.scrub)
        self.info=label(mid,'',11)
        self.info.pack(side='bottom',fill='x',padx=7,pady=4)
        self.screen=tk.Canvas(mid,bg='#060d13',highlightthickness=0)
        self.screen.pack(fill='both',expand=True,padx=6)
        self.screen.bind('<Configure>',lambda e:self.draw())
        self.screen.bind('<Button-1>',lambda e:self.play())
        for key,fn in [('Left',lambda:self.step(-1)),('Right',lambda:self.step(1)),('Up',lambda:self.change(-1)),('Down',lambda:self.change(1)),('space',self.play),('Control-z',self.undo),('Control-s',self.confirm)]:
            r.bind('<'+key+'>',lambda e,fn=fn:self.key(fn))
        for i in range(5):r.bind(str(i+1),lambda e,i=i:self.key(lambda:self.setstart(i)))
        # Handle navigation before Tk list/tree defaults so a key moves exactly once.
        for widget in (self.list,self.tree,self.speed,self.mode):
            for key in ('Left','Right','Up','Down','space'):
                widget.bind('<'+key+'>',lambda e: self.navigate(e.keysym))
        r.protocol('WM_DELETE_WINDOW',self.close)
        if (HOME/'sample/shots.json').exists():self.load(HOME/'sample')

    def navigate(self,k):
        if k=='space':self.play()
        elif k in ('Up','Down'):self.change(1 if k=='Down' else -1)
        else:self.step(1 if k=='Right' else -1)
        return 'break'

    def key(self,fn):
        if self.cap:fn()
        return 'break'

    def close(self):
        if self.busy and not messagebox.askyesno('辨識中','關閉後背景辨識仍會繼續，確定關閉？'):return
        self.pause()
        if self.cap:self.cap.release()
        self.r.destroy()

    def choose(self):
        path=filedialog.askdirectory(title='選擇含 shots.json 的資料夾',initialdir=HOME)
        if path:self.load(Path(path))

    def load(self,path):
        self.pause()
        try:
            data=json.loads((path/'shots.json').read_text(encoding='utf8'))
            file=path/'manual.json'
            edits=json.loads(file.read_text(encoding='utf8')) if file.exists() else {}
            if not data['shots']:raise ValueError('沒有可播放的球')
            if not (path/'001_raw.mp4').exists():raise ValueError('找不到逐球影片')
        except Exception as ex:
            messagebox.showerror('開啟失敗',str(ex))
            return
        self.folder=path
        self.edits=edits
        self.hist={}
        self.shots=data['shots']
        self.fps=data['fps']
        self.title.config(text='範例  /  rally.mp4' if path==HOME/'sample' else path.name)
        self.total.config(text=f'逐球清單    {len(self.shots):02} 球')
        self.list.delete(0,'end')
        for s in self.shots:self.list.insert('end',f"  {s['clip']:02}   {s['player']} · {s['action']}")
        self.open(0)

    def pick(self,event):
        sel=self.list.curselection()
        if sel and sel[0]!=self.idx:self.open(sel[0])

    def change(self,d):
        if self.cap:self.open(max(0,min(self.idx+d,len(self.shots)-1)))

    def open(self,i):
        self.pause()
        s=self.shots[i]
        key=str(s['clip'])
        base=self.folder/f"{s['clip']:03}"
        try:
            p=np.load(str(base)+'.npy')
            with open(str(base)+'_points.csv',encoding='utf-8-sig') as f:
                rows=csv.DictReader(f)
                names=[next(rows)['joint'] for _ in range(33)]
            cap=cv2.VideoCapture(str(base)+'_raw.mp4')
            if not cap.isOpened() or int(cap.get(7))!=len(p):raise ValueError('影片與骨架長度不符')
        except Exception as ex:
            messagebox.showerror('無法開啟短片',str(ex))
            return
        if self.cap:self.cap.release()
        self.cap,self.idx,self.keyid,self.p=cap,i,key,p
        self.list.selection_clear(0,'end')
        self.list.selection_set(i)
        self.list.see(i)
        self.model=[v[0] if v else None for v in (s['estimated_frames'][n] for n in PH)]
        self.first=min(x for x in self.model if x is not None)
        self.end=self.first+len(p)-1
        self.starts=self.edits.get(key,{}).get('starts',self.model)[:]
        self.names=names
        self.frame=None
        self.tree.delete(*self.tree.get_children())
        for j in range(33):self.tree.insert('','end',iid=str(j))
        self.refresh()
        self.go(self.first)

    def refresh(self):
        rr=ranges(self.starts,self.end)
        for i,n in enumerate(PH):
            v=rr[n]
            self.jump[i].config(text=n+('   %d–%d'%tuple(v) if v else '   缺段'))
        flag='已確認' if self.edits.get(self.keyid,{}).get('confirmed') else ('已自動儲存' if self.keyid in self.edits else '模型推估')
        if self.shots[self.idx]['short_context']:flag+=' · 前後片段不完整'
        self.note.config(text=flag)

    def save(self,starts,confirmed=False):
        entry=dict(starts=starts,frames=ranges(starts,self.end),confirmed=confirmed)
        updated={**self.edits,self.keyid:entry}
        try:save_json(self.folder/'manual.json',updated)
        except OSError as ex:
            messagebox.showerror('未儲存',str(ex))
            return False
        self.edits,self.starts=updated,starts
        self.refresh()
        self.draw()
        return True

    def setstart(self,i):
        if not self.cap:return
        self.pause()
        a=self.starts[:]
        a[i]=self.pos
        # Move a single-frame contact and its follow-through together.
        if i==3 and (self.starts[4] is None or self.starts[3] is None or self.starts[4]==self.starts[3]+1 or self.pos>=self.starts[4]):
            a[4]=self.pos+1 if self.pos<self.end else None
        valid=[v for v in a if v is not None]
        if valid!=sorted(set(valid)):
            self.status.config(text='  起點必須依序遞增，請先移動相鄰階段。')
            self.r.bell()
            return
        old=self.starts
        if self.save(a):
            self.hist.setdefault(self.keyid,[]).append(old)
            self.status.config(text=f'  {PH[i]}起點已更新為 F{self.pos}  ·  Ctrl+Z 復原')

    def undo(self):
        if not self.cap:return
        stack=self.hist.get(self.keyid,[])
        if stack and self.save(stack[-1]):stack.pop()

    def reset(self):
        if self.cap:
            old=self.starts
            if self.save(self.model[:]):self.hist.setdefault(self.keyid,[]).append(old)

    def confirm(self):
        if self.cap:self.save(self.starts,True)

    def export(self):
        if not self.cap:return
        file=self.folder/'reviewed.csv'
        try:
            with file.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f)
                w.writerow(['球次','動作','狀態','階段','原片起幀','原片末幀','起秒','結束秒_不含'])
                for s in self.shots:
                    edit=self.edits.get(str(s['clip']),{})
                    state='已確認' if edit.get('confirmed') else ('已修改' if edit else '模型')
                    for name in PH:
                        v=edit.get('frames',s['estimated_frames'])[name]
                        w.writerow([s['clip'],s['action'],state,name]+([*v,round(v[0]/self.fps,5),round((v[1]+1)/self.fps,5)] if v else ['']*4))
            self.status.config(text='  已匯出 '+str(file))
        except OSError as ex:messagebox.showerror('匯出失敗',str(ex))
    def pause(self):
        if self.timer is not None:self.r.after_cancel(self.timer)
        self.timer=None
        self.playbtn.config(text='播放')

    def step(self,d):
        if self.cap:self.go(self.pos+d)

    def scrub(self,e):
        if self.cap:self.go(self.first+int(e.x*len(self.p)/max(1,self.line.winfo_width())))

    def go(self,x,playing=False):
        if not self.cap or x is None:return
        if not playing:self.pause()
        x=max(self.first,min(x,self.end))
        i=x-self.first
        if self.frame is None or x!=self.pos:
            if int(self.cap.get(1))!=i:self.cap.set(1,i)
            ok,f=self.cap.read()
            if not ok:
                self.pause()
                self.status.config(text='  無法解碼此幀')
                return
            self.frame=f
            self.pos=x
        self.draw()

    def play(self):
        if not self.cap:return
        if self.timer is not None:return self.pause()
        if self.pos==self.end:self.go(self.first)
        self.playbtn.config(text='暫停')
        self.timer=self.r.after(round(1000/self.fps/float(self.speed.get())),self.tick)

    def tick(self):
        before=time.monotonic()
        if self.pos==self.end and not self.loop.get():return self.pause()
        self.go(self.first if self.pos==self.end else self.pos+1,True)
        if self.timer is not None:
            self.timer=self.r.after(max(1,round(1000/self.fps/float(self.speed.get())-1000*(time.monotonic()-before))),self.tick)

    def draw(self):
        if not self.cap or self.frame is None:return
        i=self.pos-self.first
        p=self.p[i]
        sel=self.tree.selection()
        chosen=int(sel[0]) if sel else -1
        for j,(x,y,v) in enumerate(p):
            name=self.names[j].replace('LEFT_','L.').replace('RIGHT_','R.')
            vals=[f'{j} {name}',f'{x:.0f}',f'{y:.0f}',f'{v:.2f}'] if np.isfinite(v) else [f'{j} {name}','–','–','–']
            self.tree.item(str(j),values=vals)
        h,w=self.frame.shape[:2]
        l,t=0,0
        f=self.frame
        good=np.isfinite(p).all(1)&(p[:,2]>=.4)
        if self.zoom.get() and good.any():
            pts=p[good,:2]
            cx,cy=np.median(pts,0)
            radius=int(max(64,np.ptp(pts,axis=0).max()*.85))
            l,t=max(0,int(cx)-radius),max(0,int(cy)-radius)
            f=f[t:int(cy)+radius,l:int(cx)+radius]
            if not f.size:f,l,t=self.frame,0,0
        height,width=f.shape[:2]
        scale=min(self.screen.winfo_width()/width,self.screen.winfo_height()/height)
        f=cv2.resize(f,(max(1,round(scale*width)),max(1,round(scale*height))))
        xy={j:(round((x-l)*scale),round((y-t)*scale)) for j,(x,y,v) in enumerate(p) if np.isfinite(v)}
        if self.overlay.get():
            for a,b in LINKS:
                if good[a] and good[b]:
                    for color,r in [((27,22,17),4),((174,255,88),2)]:cv2.line(f,xy[a],xy[b],color,r,cv2.LINE_AA)
            for j,point in xy.items():
                if good[j]:cv2.circle(f,point,3,(25,149,255),-1,cv2.LINE_AA)
        if chosen in xy:cv2.circle(f,xy[chosen],10,(255,85,245),3,cv2.LINE_AA)
        self.photo=ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB)))
        self.screen.delete('all')
        self.screen.create_image(self.screen.winfo_width()/2,self.screen.winfo_height()/2,image=self.photo)
        c=self.line
        c.delete('all')
        dx=c.winfo_width()/len(self.p)
        phase='未標註'
        for j,(n,v) in enumerate(ranges(self.starts,self.end).items()):
            if v is None:continue
            x=(v[0]-self.first)*dx
            y=(v[1]+1-self.first)*dx
            c.create_rectangle(x,6,y,34,fill=COL[j],outline=BG)
            if y-x>35:c.create_text((x+y)/2,20,text=n,fill=BG)
            if v[0]<=self.pos<=v[1]:phase=n
        x=(i+.5)*dx
        c.create_line(x,0,x,41,width=4,fill=BG)
        c.create_line(x,0,x,41,width=2,fill='white')
        self.info.config(text=f'  {phase}    原片 F{self.pos}   {self.pos/self.fps:.3f} s    ｜   短片 {i+1} / {len(self.p)}    ｜   可見 {good.sum()}/33')

    def run(self):
        if self.busy:return
        self.pause()
        video=filedialog.askopenfilename(title='選擇網球影片',filetypes=[('影片','*.mp4 *.mov *.avi *.mkv *.m4v'),('所有檔案','*')])
        if not video:return
        self.busy=True
        self.status.config(text='  正在辨識 '+Path(video).name+'，可繼續檢查目前短片。')
        q=queue.Queue()
        mode=['court','solo'][self.mode.current()]
        def worker():
            try:
                proc=subprocess.Popen([sys.executable,'-u',str(HOME/'stroke.py'),video,'--mode',mode],
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',creationflags=subprocess.CREATE_NO_WINDOW)
                lines=[]
                for line in proc.stdout:
                    line=line.strip()
                    lines.append(line)
                    if line.endswith(' shots') or line[:1].isdigit():q.put(('progress',line))
                code=proc.wait()
                result=next((x[3:] for x in reversed(lines) if x.startswith('完成 ')),None)
                q.put(('done',result) if not code and result else ('error','\n'.join(lines[-5:])))
            except Exception as exc:q.put(('error',str(exc)))
        def poll():
            while not q.empty():
                tag,value=q.get()
                if tag=='progress':
                    self.status.config(text='  辨識中  '+value[:80])
                    continue
                self.busy=False
                if tag=='done':
                    self.load(Path(value))
                    self.status.config(text='  辨識完成  '+value)
                else:
                    self.status.config(text='  本次未產生短片')
                    messagebox.showwarning('未產生短片',value)
                return
            self.r.after(200,poll)
        threading.Thread(target=worker,daemon=True).start()
        poll()

if __name__=='__main__':
    root=tk.Tk()
    app=Review(root)
    root.mainloop()

