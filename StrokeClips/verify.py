from pathlib import Path
import csv,json,cv2,sys
folder=Path(sys.argv[1])
data=json.loads((folder/'shots.json').read_text(encoding='utf8'))
for e in data['shots']:
    p=folder/f"{e['clip']:03}"
    with open(str(p)+'_points.csv',encoding='utf-8-sig') as f:
        rows=list(csv.DictReader(f))
    spans=e['estimated_frames']
    expected=[(i,s) for s,r in spans.items() if r for i in range(r[0],r[1]+1)]
    assert [(int(r['frame']),r['estimated_phase']) for r in rows[::33]]==expected
    assert len(rows)==33*len(expected)
    assert spans['擊球']==[e['spot']['frame']]*2
    for kind in ('raw','pose'):
        cap=cv2.VideoCapture(str(p)+'_'+kind+'.mp4')
        assert abs(cap.get(5)-data['fps'])<.01
        count=0
        while cap.read()[0]:count+=1
        cap.release()
        assert count==len(expected)
    print(p,count,'PASS')
