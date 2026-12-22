"""Model adapters. Only fixed graphs built here can reach the GPU service."""
from compute import *
from graphs import build
import tempfile,math
NAMES={'A':'SAM 2.1 Hiera Tiny','B':'Wan 2.1 VACE 1.3B','C':'FLUX.2 klein 4B','D':'Qwen3 4B Q4_K_M','E1':'Whisper base','E2':'Piper sv_SE nst','F':'Wan 2.2 TI2V 5B','G':'Wan 2.2 Animate 14B INT8'}
JOBS={'sam':'A','vace':'B','image':'C','story':'D','asr':'E1','tts':'E2','t2v':'F','i2v':'F'}
TESTS={'A':['sam'],'B':['vace-raw'],'C':['castle-ai','castle-edited'],'D':['story','story-revised'],'E1':['speech'],'E2':['speech'],'F':['winter','winter-i2v'],'G':[]}
def groups(group):
    return [f for f in FILES if f['group']==group or group in ('F','G') and 'umt5' in f['name']]
def models():
    record=read(H/'reports/files.json',{})
    res=[]
    for group,name in NAMES.items():
        files=groups(group)
        checked=True
        for f in files:
            p=source(f)
            info=record.get(f['target'],{})
            if not (p.exists() and p.stat().st_size==f['size'] and info.get('mtime')==p.stat().st_mtime_ns and info.get('revision')==f['revision'] and info.get('verified')):
                checked=False;break
        ready=checked and bool(TESTS[group]) and all((H/'reports'/(t+'.json')).exists() for t in TESTS[group])
        why='Lokalt inferensprov klart' if ready else 'Självtest krävs' if checked else 'Filer saknas eller behöver verifieras'
        if group=='G':why='INT8-vikt 18,41 GB plus 6,74 GB textkodare, VAE, ansikts- och poseanalys. För lite ledigt minne för verifierad körning här.'
        if group=='B' and ready:why='Maskerad inferens klar. Snitt och knappar kan avvika från referensen.'
        if group=='E1' and ready:why='Tidsatt svensk text testad. Kontrollera ord och tider.'
        res.append(dict(id=group,name=name,installed=checked,ready=ready,size=sum(f['size'] for f in files),license=files[0]['license'],message=why))
    return res

def frame_for(path,w,h):
    from render_media import Library,Reader,resize
    item=Library({'ref':path}).get('ref')
    with Reader(item,item.scaled(w,h,'contain'),24) as reader:return resize(reader.at(0),w,h,'contain')
def encode(path,images,fps):
    import numpy as np
    from render_media import pipe
    it=iter(images)
    first=next(it);h,w=first.shape[:2]
    import itertools
    with pipe(['-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-framerate',fps,'-i','pipe:0','-an','-vcodec','libx264','-preset','veryfast','-crf','12','-pix_fmt','yuv420p','-movflags','+faststart',path],writing=True) as f:
        for img in itertools.chain([first],it):f.write(np.ascontiguousarray(img).tobytes())

def generate(kind,p,assets,out,progress,w,h,n):
    import cv2
    from PIL import Image
    image=kind=='image'
    ref=p.get('assetId')
    with Comfy() as c:
        if ref:cv2.imwrite(str(c.input/'ref.png'),frame_for(assets[ref],w,h))
        graph=build(kind,w,h,n,p['prompt'],p['seed'],4 if image else 22,bool(ref))
        images=c.execute(graph,progress)
        if len(images)!=n:raise RuntimeError('Fel bildantal från GPU-motorn.')
        dest=out/('bild.png' if image else 'film.mp4')
        if image:shutil.copyfile(images[0],dest)
        else:encode(dest,(cv2.imread(str(path)) for path in images),24)
    return dict(file=dest,metrics=dict(width=w,height=h,frames=n,seed=p['seed'],reference=bool(ref)))

def windows(count,size,overlap=4):
    start=0
    while start<count:
        stop=min(count,start+size)
        yield start,stop
        if stop==count:break
        start=stop-overlap

def vace(p,assets,out,progress,w,h,n):
    import cv2,numpy as np
    from render_media import Library,Reader,Ramp,resize
    from render_masks import Masks,garment_mask,protection
    shot,fps=p['shot'],p['fps']
    if not any(m['layer']=='garment' for m in shot.get('masks',[])):raise ValueError('Markera plagget före generering.')
    media=Library(assets).get(shot['sourceAssetId'])
    total=max(1,round(min(p.get('seconds',shot['duration']),shot['duration'])*fps))
    if media.info['height']>media.info['width']:w,h=h,w
    a,b=media.scaled(w,h,'contain')
    clock=Ramp.from_shot(shot)
    opts=dict(shot.get('edit',{}))
    for k in ('feather','margin'):opts[k]=opts.get(k,0)*a/media.info['width']
    masks=Masks(shot,a,b)
    if opts.get('identityLock') and not protection(masks.at(0)).any():
        raise ValueError('IDENTITY LOCK kräver skydd i första bildrutan före generering.')
    ref=p.get('referenceId')
    identity=dict(shot={k:v for k,v in shot.items() if k not in ('dialogue','narration')},media=media.digest,fps=fps,size=[w,h,n],seed=p['seed'],prompt=p['prompt'],reference=Library(assets).get(ref).digest if ref else None,engine='vace.4/ComfyUI-0.49',weights=[x['sha256'] for x in groups('B')])
    key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    folder=H/'cache/inference'/key
    folder.mkdir(exist_ok=True,parents=True)
    windows_used=0;reused=0
    schedule=list(windows(total,n))
    with Reader(media,(a,b),fps) as reader,contextlib.ExitStack() as stack:
        c=None
        for idx,(start,end) in enumerate(schedule):
            length=end-start
            dest=folder/f'{start}-{end}.npy'
            if dest.exists():
                reused+=1;continue
            if c is None:
                c=stack.enter_context(Comfy())
                if ref:cv2.imwrite(str(c.input/'ref.png'),frame_for(assets[ref],w,h))
            frames=[];alpha=[]
            for j in range(start,end):
                raw=reader.at(round((shot['sourceIn']+clock.source(j/fps))*fps))
                frames.append(resize(raw,w,h,'contain'))
                regions=masks.at(j)
                if opts.get('identityLock') and not protection(regions).any():
                    raise ValueError(f'IDENTITY LOCK saknar skydd i bildruta {j}.')
                alpha.append(resize(garment_mask(regions,opts),w,h,'contain'))
            padded=max(5,1+4*math.ceil((length-1)/4))
            if np.max(alpha)<10:result=np.stack(frames)
            else:
                video=frames+[frames[-1]]*(padded-length)
                edit=alpha+[alpha[-1]]*(padded-length)
                if not idx and ref:
                    # An approved reference can anchor the first garment without changing the face.
                    anchor=frame_for(assets[ref],w,h)
                    video[0]=np.where((edit[0]>127)[:,:,None],anchor,video[0])
                    edit[0]=np.zeros_like(edit[0])
                if idx:
                    prev=folder/f'{schedule[idx-1][0]}-{schedule[idx-1][1]}.npy'
                    # Anchor the new window to the previous generated frame.
                    video[0]=np.load(prev,allow_pickle=False,mmap_mode='r')[-4].copy()
                    edit[0]=np.zeros_like(edit[0])
                for name,imgs in [('video',video),('mask',[cv2.cvtColor(x,cv2.COLOR_GRAY2BGR) for x in edit])]:
                    encode(c.input/(name+'.mp4'),imgs,fps)
                g=build('vace',w,h,padded,p['prompt'],p['seed'],22,bool(ref))
                outputs=c.execute(g,lambda f,msg:progress((idx+f)/len(schedule),f'Del {idx+1}/{len(schedule)} · {msg}'))
                if len(outputs)!=padded:raise RuntimeError('Fel längd från VACE')
                rgb=np.stack([cv2.imread(str(path)) for path in outputs[:length]])
                weights=np.asarray(alpha,dtype=np.float32)[...,None]/255.
                result=np.rint(weights*rgb+(1-weights)*np.stack(frames)).astype(np.uint8)
                windows_used+=1
            with dest.with_suffix('.tmp').open('wb') as f:np.save(f,result)
            dest.with_suffix('.tmp').replace(dest)
    contribution=[]
    def joined():
        from render_reference import ReferenceLock
        previous=None
        guide=ReferenceLock(frame_for(assets[ref],w,h)) if ref else None
        keep=contextlib.ExitStack()
        originals=keep.enter_context(Reader(media,(a,b),fps)) if guide else None
        for idx,(start,end) in enumerate(schedule):
            block=np.load(folder/f'{start}-{end}.npy',allow_pickle=False,mmap_mode='r')
            for j,arr in enumerate(block):
                if idx<len(schedule)-1 and j>=len(block)-4:continue
                if idx and j<4:
                    weight=(j+1)/5
                    arr=cv2.addWeighted(previous[-4+j],1-weight,arr,weight,0)
                if guide:
                    k=start+j
                    src=originals.at(round((shot['sourceIn']+clock.source(k/fps))*fps))
                    mask=resize(garment_mask(masks.at(k),opts),w,h,'contain')
                    arr=guide.approved(resize(src,w,h,'contain'),mask,arr)
                    contribution.append(guide.reference_weight)
                x=(w-a)//2;y=(h-b)//2
                yield cv2.resize(arr[y:y+b,x:x+a],(a+a%2,b+b%2))
            previous=block
        keep.close()
    dest=out/'plagg.mp4'
    encode(dest,joined(),fps)
    return dict(file=dest,metrics=dict(width=w,height=h,frames=total,generatedWindows=windows_used,reused=reused,seed=p['seed'],referenceWeight=round(sum(contribution)/max(1,len(contribution)),4)))

def memory_error(exc):
    if isinstance(exc,MemoryError):
        return True
    # Match memory exhaustion, never a generic frame/parameter error.
    return bool(re.search(r"out[ _-]of[ _-]memory|outofmemoryerror|\bOOM\b|too little (?:V?RAM|memory)|"
                          r"(?:failed|unable|cannot) to allocate|allocation (?:failed|on device)|"
                          r"not enough (?:V?RAM|memory)|för lite ledigt (?:V?RAM|minne)",
                          str(exc),re.I))

def run(kind,params,assets,out,progress):
    init()
    if kind=='repair':
        g=params['modelId']
        if g=='G':raise RuntimeError(models()[-1]['message'])
        if os.environ.get('FILMSTUDIO_OFFLINE')=='1':raise RuntimeError('Reparation kräver omstart utan --offline.')
        errors=install(g)
        if errors:raise RuntimeError(errors[0])
        from acceptance import verify_one
        verify_one(g)
        return {'text':'Verifierad '+NAMES[g]}
    mid=JOBS[kind]
    if not next(m for m in models() if m['id']==mid)['installed']:raise ValueError('Modellfiler saknas för '+NAMES[mid])
    progress(.02,NAMES[mid]+' startar')
    meter=Meter()
    try:
        if kind=='sam':
            from segment import track
            result=track(params,assets,progress)
        elif kind=='story':
            from writer import screenplay
            result=dict(project=screenplay(params,progress))
        elif kind in ('asr','tts'):
            from voices import speech,speech_text
            if kind=='tts':
                dest=out/'berattare.wav'
                speech(params['text'],dest)
                result=dict(file=dest)
            else:result=speech_text(assets[params['assetId']])
        else:
            profiles = {
                'vace': [(448,256,17),(384,224,17),(320,192,9)],
                'image': [(768,448,1),(640,384,1),(512,320,1)]
            }.get(kind, [(512,288,33),(448,256,33),(384,224,17)])
            profile=tuple(read(H/'data'/f'{mid}-profile.json',profiles[0]))
            for i,(w,h,n) in enumerate(profiles[profiles.index(profile):] if profile in profiles else profiles):
                try:
                    result=(vace(params,assets,out,progress,w,h,n) if kind=='vace' else generate(kind,params,assets,out,progress,w,h,n))
                    result.setdefault('metrics',{})['memoryRetries']=i
                    atomic(H/'data'/f'{mid}-profile.json',[w,h,n])
                    break
                except (MemoryError,RuntimeError) as e:
                    if not memory_error(e) or (w,h,n)==profiles[-1]:raise
                    progress(.02,'Minnet tog slut. Nytt försök med mindre profil.')
                    time.sleep(2)
        result.setdefault('metrics',{}).update(**meter.finish(),model=NAMES[mid])
        progress(1.,'Klar')
        return result
    finally:meter.finish()
