from compute import *
from render_media import Library,Reader,Ramp
import cv2,numpy as np
from render_masks import mask_frame, LAYERS

def sample(shot,fps,a,b,assets):
    media=Library(assets).get(shot['sourceAssetId'])
    size=media.scaled(896,640,'contain')
    clock=Ramp.from_shot(shot)
    with Reader(media,size,fps) as reader:
        return np.stack([reader.at(round((shot['sourceIn']+clock.source(i/fps))*fps))[:,:,::-1] for i in range(a,b+1)])
def _track(shot,fps,a,b,assets,progress):
    root=H/'cache/inference'/uuid.uuid4().hex
    root.mkdir(exist_ok=True,parents=True)
    frames=sample(shot,fps,a,b,assets)
    n,h,w,_=frames.shape
    np.save(root/'frames.npy',frames)
    inputs={}
    for layer in LAYERS:
        keys=sorted(set(x['frame'] for x in shot['masks'] if x['layer']==layer and a<=x['frame']<=b))
        for key in keys:
            marks=[x for x in shot['masks'] if x['layer']==layer and x['frame']==key]
            args=dict(frame_idx=key-a)
            if any(x['type'] in ('polygon','erase','brush') for x in marks):
                arr=mask_frame(shot,key,w,h)[layer]
                if not arr.any():continue
                args['input_masks']=f'{layer}-{key}.npy'
                np.save(root/args['input_masks'],arr>0)
            else:
                points=[x for x in marks if x['type'] in ('positive','negative')]
                boxes=[x for x in marks if x['type']=='box']
                if points:
                    args['input_points']=[[[[p['points'][0][0]*w,p['points'][0][1]*h] for p in points]]]
                    args['input_labels']=[[[int(p['type']=='positive') for p in points]]]
                if boxes:
                    xy=np.asarray(boxes[-1]['points'])*[w,h]
                    args['input_boxes']=[[[*xy.min(axis=0).tolist(),*xy.max(axis=0).tolist()]]]
                if not boxes and not any(p['type']=='positive' for p in points):continue
            inputs.setdefault(layer,[]).append(args)
    if not inputs:raise ValueError('Markera personen eller plagget i det valda intervallet först.')
    atomic(root/'inputs.json',inputs)
    progress(.12,'SAM 2.1 spårar framåt och bakåt')
    with (H/'logs/sam.log').open('wb') as log:
        proc=subprocess.run([gpu(),'-B',BASE/'sam_worker.py',H/'models/sam',root],env=environment(),stdout=log,stderr=subprocess.STDOUT,timeout=600,creationflags=0x08000000)
    if proc.returncode==42:raise MemoryError('SAM 2.1 fick slut på minne.')
    if proc.returncode:raise RuntimeError('Spårningen misslyckades. Se logs/sam.log.')
    masks=[]
    risk=[]
    with np.load(root/'masks.npz',allow_pickle=False) as data:
        for layer in data.files:
            last=None
            for index,arr in enumerate(data[layer]):
                area=int(np.sum(arr>0))
                if area<80 or last and abs(area-last)>last*.28:risk.append(index+a)
                last=area
                contours=cv2.findContours(arr,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
                for contour in sorted(contours,key=cv2.contourArea,reverse=True)[:5]:
                    if cv2.contourArea(contour)<50:continue
                    pts=cv2.approxPolyDP(contour,1.3,True).reshape(-1,2)
                    if len(pts)>=3:masks.append(dict(frame=index+a,layer=layer,type='polygon',points=(pts/[w,h]).round(5).tolist(),radius=.005))
    if not masks:raise ValueError('Ingen mask hittades. Lägg till en ruta eller fler positiva punkter.')
    return dict(masks=masks,riskFrames=sorted(set(risk)),metrics=read(root/'metrics.json',{}))
def track(p,assets,progress):
    """Propagate from a real correction key. Retry only failed CUDA windows."""
    shot=p['shot']
    a,b=sorted([p['from'],p['to']])
    window=32
    retries=0
    if b-a<=window:
        try:
            result=_track(shot,p['fps'],a,b,assets,progress)
            result['metrics']['memoryRetries']=0
            return result
        except MemoryError:
            if b-a<=8:
                raise
            retries=1
            window=16 if b-a>16 else 8
            progress(.01,f'SAM startar om med högst {window+1} bilder.')
    seed=next((x['frame'] for x in shot.get('masks',[]) if a<=x['frame']<=b
               and x['type'] not in ['negative','erase']),None)
    if seed is None:
        raise ValueError('Markera objektet inom spårningsområdet.')
    merged=[];risk=set();measures=[]
    done=0
    for direction,end in [(1,b),(-1,a)]:
        k=seed
        while k!=end:
            j=k+direction*min(window,abs(end-k))
            x,y=sorted((k,j))
            initial=[s for s in shot['masks'] if x<=s['frame']<=y]
            manual={s['layer'] for s in initial if s['frame']==k}
            initial.extend(s for s in merged if s['frame']==k and s['layer'] not in manual)
            if not initial:
                raise ValueError(f'Spårningen tappade objektet. Lägg till en markering vid ruta {k}.')
            try:
                r=_track(dict(shot,masks=initial),p['fps'],x,y,assets,
                         lambda v,msg:progress((done+v*abs(k-j))/(b-a),msg))
            except MemoryError:
                if y-x<=8:
                    raise
                retries+=1
                window=16 if y-x>16 else 8
                progress(done/(b-a),f'SAM försöker igen med högst {window+1} bilder.')
                continue
            existing={(s['layer'],s['frame']) for s in merged if s['frame']==k}
            merged.extend(m for m in r['masks'] if (m['layer'],m['frame']) not in existing)
            risk.update(r['riskFrames']);measures.append(r['metrics'])
            done+=abs(k-j)
            k=j
    return dict(masks=merged,riskFrames=sorted(risk),metrics=dict(windows=measures,memoryRetries=retries))


if __name__=='__main__':
    m=Meter()
    shot=dict(sourceAssetId='test',sourceIn=4,duration=2,masks=[dict(type='box',points=[[.16,.04],[.70,.99]],frame=8,layer='person',radius=.01),dict(type='positive',points=[[.36,.78]],frame=8,layer='garment',radius=.01),dict(type='negative',points=[[.4,.32]],frame=8,layer='garment',radius=.01)])
    r=track({'shot':shot,'fps':24,'from':0,'to':16},{'test':H/'exports/demo/original.mp4'},print)
    shot.update(masks=r['masks'])
    arr=mask_frame(shot,8,640,360)
    cv2.imwrite(str(H/'reports/sam.png'),cv2.merge([arr['garment'],arr['person'],arr['garment']]))
    r['metrics'].update(m.finish())
    atomic(H/'reports/sam.json',r)
    print(r['metrics'])
