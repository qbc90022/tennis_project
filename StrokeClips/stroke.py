import os,sys,shutil,json,tempfile,subprocess,argparse,csv
from pathlib import Path
from datetime import datetime
import numpy as np, cv2, torch
import mediapipe as mp
from PIL import Image,ImageDraw,ImageFont
HOME=Path(__file__).resolve().parent
ROOT=HOME.parent
sys.path.insert(0,str(ROOT/'CTR-GCN'))
from model.ctrgcn import Model
from graph.tools import get_spatial_graph
torch.set_num_threads(5)
edges=[(0,1),(0,2),(1,3),(2,4),(3,5),(4,6),(1,7),(2,8),(7,9),(8,10),(9,11),(10,12),(7,8),(1,2)]
ids=[0,11,12,13,14,15,16,23,24,25,26,27,28]
stages='啟動 拉拍 出拍 擊球 收拍'.split()
class Body:
    def __init__(self):
        self.A=get_spatial_graph(13,[(i,i) for i in range(13)],edges,[(b,a) for a,b in edges])

def locate(det,f,side,last):
    h,w=f.shape[:2]
    y=int(h*(.24 if side=='far' else .75))
    r=int(h*(.15 if side=='far' else .22))
    boxes=[(w//2,h//2,max(w,h))] if side=='solo' else []
    if not boxes:
        if last is not None: boxes.append((*last,r))
        boxes.extend((x,y,r) for x in sorted(range(r,w,r),key=lambda x:abs(x-w/2)))
    best=None
    for x,y,r in boxes:
        l,t=max(0,x-r),max(0,y-r)
        crop=f[t:y+r,l:x+r]
        if not crop.size:continue
        a=det.process(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)).pose_landmarks
        if not a:continue
        p=np.array([(v.x*crop.shape[1]+l,v.y*crop.shape[0]+t,v.visibility) for v in a.landmark])
        cx,cy=p[[11,12,23,24],:2].mean(0).astype(int)
        if not (0<=cx<w and 0<=cy<h):continue
        if side!='solo' and ((cy<h*.48)!=(side=='far') or abs(cx-x)>.88*r):continue
        score=p[ids,2].mean()-.15*abs(cx-x)/r
        if score>.42 and (best is None or score>best[0]):best=score,p,(cx,cy)
        if score>.70:break
    return (best[1],best[2]) if best else (np.full((33,3),np.nan),None)

def extract(out,events,fps,n,mode):
    cap=cv2.VideoCapture(str(source(out)))
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(Path(mp.__file__).parent/'modules',Path(tmp)/'mediapipe/modules')
        sys.modules['mediapipe.python.solution_base'].__file__=str(Path(tmp)/'mediapipe/python/solution_base.py')
        with mp.solutions.pose.Pose(static_image_mode=True,min_detection_confidence=.25) as det:
            for j,e in enumerate(events,1):
                k=e['frame']
                a=max(0,k-round(.85*fps))
                b=min(n-1,k+round(.65*fps))
                side='solo' if mode=='solo' else e['label'].split('_')[0]
                cap.set(1,a)
                track={}
                for direction in (1,-1):
                    last=None
                    for i in range(k,b+1) if direction==1 else range(k-1,a-1,-1):
                        if i==k:
                            frames=[]
                            for _ in range(a,b+1):
                                ok,f=cap.read()
                                if not ok:raise RuntimeError('decode failed')
                                frames.append(f)
                        if i==k-1:last=center
                        track[i],last=locate(det,frames[i-a],side,last)
                        if i==k:center=last
                p=np.array([track[i] for i in range(a,b+1)])
                np.save(out/f'{j:03}.npy',p)
                print(j,k,side,np.isfinite(p[:,0,0]).sum(),len(p),flush=True)
    cap.release()

def source(out):
    return next(x for x in out.glob('source.*') if x.suffix!='.json')

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('video',nargs='?',type=Path)
    cli.add_argument('--mode',choices=['court','solo'],default='court')
    cli.add_argument('--resume',type=Path)
    cli.add_argument('--poses-only',action='store_true')
    args=cli.parse_args()
    out=args.resume
    if not out:
        if not args.video:
            from tkinter.filedialog import askopenfilename
            s=askopenfilename(title='選取網球影片')
            if not s:return
            args.video=Path(s)
        out=HOME/'runs'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        out.mkdir(parents=True)
        video=out/('source'+args.video.suffix.lower())
        shutil.copyfile(args.video,video)
        subprocess.run([sys.executable,str(ROOT/'E2E-Spot/tennis.py'),str(video)],check=True)
    data=json.loads((out/'source.spot.json').read_text())
    fps,n=data['fps'],data['frames']
    events=[]
    for e in data['events']:
        if e['label'].endswith(('serve','swing')):
            if events and e['frame']-events[-1]['frame']<.25*fps and (args.mode=='solo' or e['label'][:3]==events[-1]['label'][:3]):
                if e['score']>events[-1]['score']:events[-1]=e
            else:events.append(e)
    print(out,len(events),'shots',flush=True)
    if not events:print('未偵測到揮拍，請確認影片視角與內容。');return
    if not (out/f'{len(events):03}.npy').exists():extract(out,events,fps,n,args.mode)
    if not args.poses_only:
        render(out,events,fps,args.mode)
        print('完成',out)

def analyze(p,k,fps,net,names):
    valid=np.isfinite(p[:,0,0])
    label='未判定'
    score=None
    a=max(1,round(k*.32))
    b=max(a+1,round(k*.69))
    method='時間比例'
    if valid.sum()>=max(5,len(p)*.5):
        raw=p[valid][:,ids,:2].reshape(valid.sum(),-1)
        def sample(t):
            return np.stack([np.interp(t,np.flatnonzero(valid),c) for c in raw.T],1).reshape(-1,13,2)
        x=sample(np.linspace(0,len(p)-1,32))
        x-=x[:,7:9].mean(1,keepdims=True)
        x=np.clip(x/max(.001,np.linalg.norm(x[:,1:3].mean(1),axis=-1).mean()),-4,4)
        x=np.concatenate([x,np.linalg.norm(x,axis=-1,keepdims=True)],-1)
        with torch.no_grad():
            prob=net(torch.tensor(x,dtype=torch.float32).permute(2,0,1)[None,...,None].contiguous()).softmax(1)[0]
        label=names[int(prob.argmax())]
        score=round(float(prob.max()),4)
        if k>=7 and valid[:k].mean()>.65:
            q=sample(np.arange(len(p)))
            wrist=q[:,5:7]-q[:,7:9].mean(1,keepdims=True)
            smooth=np.array([wrist[max(i-1,0):i+2].mean(0) for i in range(len(p))])
            speed=np.linalg.norm(np.gradient(smooth,axis=0),axis=-1)
            hand=speed[k-4:k+1].sum(0).argmax()
            if np.nanmean(p[:k,15+hand,2])>.48:
                # Last slow point before acceleration, then onset of backswing.
                lo,hi=round(.48*k),round(.88*k)
                b=lo+int(speed[lo:hi,hand].argmin())
                a=1+int(speed[1:b-1,hand].argmin())
                method='腕部相對髖部速度谷值'
    return label,score,a,b,method

def render(out,events,fps,mode):
    ck=torch.load(ROOT/'CTR-GCN/fine10.pt',map_location='cpu',weights_only=True)
    net=Model(num_class=10,num_person=1,num_point=13,graph='__main__.Body',base_channel=16,drop_out=.2)
    net.load_state_dict(ck['model'])
    net.eval()
    cap=cv2.VideoCapture(str(source(out)))
    font=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',24)
    report=[]
    previews=[]
    for j,e in enumerate(events,1):
        p=np.load(out/f'{j:03}.npy')
        start=max(0,e['frame']-round(.85*fps))
        k=e['frame']-start
        label,score,a,b,method=analyze(p,k,fps,net,ck['classes'])
        phase=[3 if i==k else 4 if i>k else 0 if i<a else 1 if i<b else 2 for i in range(len(p))]
        ranges={}
        for ix,name in enumerate(stages):
            frames=[start+i for i,v in enumerate(phase) if v==ix]
            ranges[name]=[frames[0],frames[-1]] if frames else None
        side='單人' if mode=='solo' else ('近場' if e['label'].startswith('near') else '遠場')
        report.append(dict(clip=j,spot=e,player=side,action=label,action_score=score,estimated_frames=ranges,method=method,short_context=k<round(.85*fps) or len(p)-1-k<round(.65*fps)))
        print(j,label,score,ranges,flush=True)
        cap.set(1,start)
        w,h=int(cap.get(3)),int(cap.get(4))
        W=960
        H=2*round(h*W/w/2)
        def writer(name,size):
            v=cv2.VideoWriter(str(out/f'{j:03}_{name}.mp4'),cv2.VideoWriter_fourcc(*'mp4v'),fps,size)
            if not v.isOpened():raise IOError(name)
            return v
        clean=writer('raw',(w,h))
        marked=writer('pose',(W,H+92))
        with open(out/f'{j:03}_points.csv','w',encoding='utf-8-sig',newline='') as file:
            rows=csv.writer(file)
            rows.writerow(['frame','seconds','estimated_phase','joint_id','joint','x_px','y_px','visibility'])
            for i,pts in enumerate(p):
                ok,f=cap.read()
                if not ok:raise IOError('decode')
                clean.write(f)
                f=cv2.resize(f,(W,H))
                z=phase[i]
                for m,(x,y,v) in enumerate(pts):
                    rows.writerow([start+i,round((start+i)/fps,5),stages[z],m,mp.solutions.pose.PoseLandmark(m).name,*np.round([x,y,v],4)])
                xy={m:(round(x*W/w),round(y*H/h)) for m,(x,y,v) in enumerate(pts) if v>=.4}
                for u,v in mp.solutions.pose.POSE_CONNECTIONS:
                    if min(u,v)>=11 and u in xy and v in xy:
                        for col,r in [((33,30,14),5),((97,255,196),2)]:cv2.line(f,xy[u],xy[v],col,r,cv2.LINE_AA)
                for m in ids:
                    if m in xy:cv2.circle(f,xy[m],4,(20,125,255),-1,cv2.LINE_AA)
                panel=Image.new('RGB',(W,92),'#10252e')
                d=ImageDraw.Draw(panel)
                d.text((16,4),f'#{j:02}   {side}  ·  {label}      {(start+i)/fps:.3f} s    F{start+i}        階段推估  /  擊球候選 F{e["frame"]}',font=font,fill='white')
                for m,name in enumerate(stages):
                    x=m*192
                    if m==z:d.rounded_rectangle((x+5,44,x+187,86),7,fill='#c1ff66')
                    d.text((x+96,65),name,font=font,anchor='mm',fill='#10252e' if m==z else '#acc4cd')
                frame=np.vstack([f,np.asarray(panel)[:,:,::-1]])
                marked.write(frame)
                if i==k and j<=10:previews.append(cv2.resize(frame,(576,round(len(frame)*.6))))
        clean.release()
        marked.release()
    cap.release()
    (out/'shots.json').write_text(json.dumps(dict(fps=fps,shots=report),ensure_ascii=False,indent=2),encoding='utf8')
    cv2.imencode('.jpg',np.vstack(previews[:10]))[1].tofile(str(out/'preview.jpg'))

if __name__=='__main__':main()


