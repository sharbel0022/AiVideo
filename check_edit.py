from engines import *
import cv2,numpy as np
from trial import coat
D=H/'exports/demo'
data=read(D/'project.json',{})
shot=data['shots'][1]
shot.update(sourceAssetId='video',sourceIn=5.,duration=1.25,edit=dict(feather=2,margin=4))
shot['masks']=[dict(m,frame=m['frame']-48) for m in shot['masks'] if 48<=m['frame']<80]
params=dict(shot=shot,fps=24,seed=592,prompt='Blue long tailored double-breasted military officer uniform coat with two columns of bright silver metal buttons and pointed wide folded lapels. '+coat,referenceId='ref')
out=H/'reports/coat';out.mkdir(exist_ok=True)
t=time.monotonic()
r=run('vace',params,{'video':D/'original.mp4','ref':D/'reference.png'},out,print)
r['file']=str(r['file'])
cap=cv2.VideoCapture(r['file'])
frames=[]
while True:
    ok,f=cap.read()
    if not ok:break
    frames.append(f)
cap.release()
assert len(frames)==30
cv2.imwrite(str(out/'contact.png'),np.vstack([np.hstack([frames[i],frames[j]]) for i,j in [(0,7),(13,15),(17,29)]]))
atomic(out/'metrics.json',r)
print(r)
