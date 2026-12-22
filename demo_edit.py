"""Deterministic sample grade, sound design and verification of mask compositing."""
import contextlib
import math
import os
import random

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from render_masks import compose

from demo_art import FPS, H, TAU, W, Art, actor, ease, hall, halo, over, pine, room, snow, source, sparkle, winter
from demo_coat import ANCHOR, Coat
from demo_io import OUT, RATE, encode, roomtone, save, save_audio, tone

FIRST=3
CHANGE=4.2
SECOND=8
END=12


def score():
    t=np.arange(RATE*END)/RATE
    music=np.zeros_like(t)
    # Soft bowed pad, celesta melody and key chime, all synthesized locally.
    for offset,frequencies in [(0,[146.83,220,293.66,349.23]),(3.2,[174.61,261.63,329.63,392]),(6.2,[196,293.66,349.23,440]),(8,[146.83,220,329.63,369.99,440])]:
        time=t-offset
        envelope=np.minimum(1,np.maximum(time,0)/1.2)*np.minimum(1,np.maximum(5-time,0)/2.3)
        for f in frequencies:
            music+=.012*envelope*(np.sin(TAU*f*time)+.67*np.sin(TAU*(f-.6)*time))
    for offset,midi in [(0,62),(.41,69),(.94,77),(1.83,76),(2.65,74),(3.3,69),(3.72,74),(4.1,81),(4.5,84),(5.39,81),(6.1,79),(6.62,74),(7.22,77),(8,76),(8.44,81),(9.05,86),(9.63,81),(10.1,74),(10.12,78),(10.15,81),(10.21,86)]:
        music+=.045*tone(t-offset,440*2**((midi-69)/12),.76)
    for i,f in enumerate((880,1108.73,1318.51,1760,2217.46,2637.02)):
        music+=.034*tone(t-4.1-.08*i,f,1.18)
    rng=np.random.default_rng(42)
    noise=rng.normal(size=len(t))
    filtered=np.convolve(noise,np.hanning(124)/50,mode="same")
    music+=.13*filtered*(np.exp(-7*(t-4.44)**2)+.55*np.exp(-4*(t-7.77)**2)+.3*np.clip(t-7,0,1))
    music*=np.clip((END-t)*1.23,0,1)
    save_audio("music.wav",music)
    save_audio("compare.wav",roomtone()+music[:8*RATE])


def chart_header(right="Tecknad rock och ny miljö"):
    canvas=Image.new("RGB",(W,76),"#111523")
    draw=ImageDraw.Draw(canvas)
    root=os.path.join(os.environ.get("WINDIR","C:\\Windows"),"Fonts")
    label=ImageFont.truetype(os.path.join(root,"seguisb.ttf"),23)
    detail=ImageFont.truetype(os.path.join(root,"segoeui.ttf"),17)
    for x,col,title,caption in [(25,"#ffbe74","Original","Syntetisk testfilm"),(665,"#91dded","Resultat",right)]:
        draw.ellipse((x,33,x+11,44),fill=col)
        draw.text((x+22,37),title,font=label,anchor="lm",fill="#fbfdff")
        draw.text((x+589,37),caption,font=detail,anchor="rm",fill="#c9ccda")
    return np.asarray(canvas)


def edit_masks(idx,person,mask,guard):
    """Provide sparse, editable display-space polygons alongside the exact matte movies."""
    results=[]
    for layer,arr in [("person",person),("garment",mask),("protect",guard)]:
        threshold=cv.threshold(arr,127,255,cv.THRESH_BINARY)[1]
        contours,_=cv.findContours(threshold,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        for shape in contours:
            if cv.contourArea(shape)<40:
                continue
            approx=cv.approxPolyDP(shape,2.1,True).reshape(-1,2)
            points=[[round(float(x)/W,5),round(float(y)/H,5)] for x,y in approx]
            if len(points)>2:
                results.append(dict(frame=idx,layer=layer,type="polygon",points=points,radius=.01))
    return results


def transition(img,after,guard,t,key):
    if t<CHANGE-.5:
        return img
    result=after
    x,y=key
    if t<CHANGE+.72:
        distance=cv.magnitude(*np.meshgrid(np.arange(W,dtype="f")-x,np.arange(H,dtype="f")-y))
        radius=(t-(CHANGE-.5))*815
        alpha=np.clip((radius-distance)/82+1,0.,1.)
        w=cv.cvtColor(alpha,cv.COLOR_GRAY2RGB)
        result=cv.add(cv.multiply(after,w,dtype=cv.CV_8U),cv.multiply(img,1-w,dtype=cv.CV_8U))
        rim=np.maximum(0,1-np.abs(radius-distance+48)/114)**2
        result=cv.add(result,(rim[:,:,None]*np.float32([139,114,71])).astype(np.uint8))
    # Magical light and atmospheric particles outside the protected region.
    rng=random.Random(274)
    pen=Art(result)
    halo(result,x,y,224,(90,65,21))
    for _ in range(72):
        offset=rng.uniform(-.48,.46)
        delta=t-CHANGE-offset
        angle=rng.random()*TAU
        speed=rng.uniform(45,305)
        radius=rng.uniform(6,23)
        if .02<delta<1.6:
            px=x+math.cos(angle)*delta*speed
            py=y+math.sin(angle)*delta*speed-34*delta**2
            sparkle(pen,px,py,radius*math.sin(delta*math.pi/1.6),"fff8bf")
    cv.copyTo(img,guard,result)
    return result


def transformed(img,mask,person,guard,key,index,wan,tracking=None):
    """Show the actual VACE result, then reveal a registered FLUX keyframe.

    On a first launch without local model outputs the original illustrated
    version is rendered instead and is explicitly labelled as such.
    """
    t=index/FPS
    backdrop=snow(hall(),t,119,.53)
    layers=dict(person=person,garment=mask,protect=guard)
    room_only=compose(img,layers,{"feather":0},background=backdrop)
    base=room_only
    if wan and 108<=index<125:
        prediction=cv.resize(wan[index-108],(W,H),interpolation=cv.INTER_CUBIC)
        weight=ease((index-107)/4)
        dyed=cv.addWeighted(img,1-weight,prediction,weight,0)
        base=compose(img,layers,{"feather":0},background=backdrop,garment=dyed)
    onset=ANCHOR if tracking else 118 if wan else 0
    if index>=onset:
        if tracking:
            outfit=tracking.project(index,img,mask,guard,wan)
            revealed=compose(img,layers,{"feather":0},background=backdrop,garment=outfit)
        else:
            coat,skin,_=actor(t,True)
            revealed=over(over(backdrop,coat),skin)
        if index-onset<5:
            edge=336+95*(index-onset)
            yy=np.arange(H,dtype=np.float32)[:,None]
            ramp=np.clip((edge-yy+23)/40,0,1)
            alpha=np.broadcast_to(ramp,(H,W)).copy()
            base=cv.blendLinear(base,revealed,1-alpha,alpha)
            flare=np.maximum(0,1-np.abs(yy-edge)/31)*mask/255
            base=cv.add(base,(flare[:,:,None]*np.float32([103,86,35])).astype(np.uint8))
        else:
            base=revealed
    cv.copyTo(img,guard,base)
    return transition(img,base,guard,t,key)


def metrics(a,b,region):
    diff=cv.absdiff(a,b)
    count=int(cv.countNonZero(region))
    if not count:
        raise AssertionError("Mätområdet är tomt.")
    maxdiff=max(cv.minMaxLoc(channel,mask=region)[1] for channel in cv.split(diff))
    return dict(max=int(maxdiff),mae=round(float(np.mean(cv.mean(diff,mask=region)[:3])),4),pixels=count)


def matte_checks(a,b,garment,person,guard,frame):
    inner=cv.erode(cv.threshold(garment,250,255,cv.THRESH_BINARY)[1],np.ones((7,7),np.uint8))
    bg=cv.erode(cv.threshold(person,0,255,cv.THRESH_BINARY_INV)[1],np.ones((7,7),np.uint8))
    d=dict(frame=frame,background=metrics(a,b,bg),garment=metrics(a,b,inner),protected=metrics(a,b,guard))
    if d["protected"]["max"]!=0:
        raise AssertionError(f"Originalpixlar ändrades i bildruta {frame}.")
    return d


def composite_clip(vace=None,flux=False):
    """Compare two backgrounds, place a drawn coat and test a moving occlusion."""
    score()
    wan=[]
    if vace:
        from demo_vace import read_frames
        wan=list(read_frames(OUT/"vace-raw.mp4"))
        if len(wan)!=17:
            raise ValueError("Felaktigt antal VACE-bildrutor.")
    header=chart_header("AI-tröja och tecknad rock") if wan else chart_header()
    if flux:
        header=chart_header("VACE + FLUX.2" if wan else "FLUX.2 · följd referens")
    save("hall.png",hall())
    save("castle.png",winter())
    save("home.png",room())
    first_masks,second_masks=[],[]
    samples=[]
    backgrounds=[]
    chart=[]
    previous=None
    seam_l1=[]
    overlap_frames=8
    split=6*FPS
    overlap={}
    frame_count=0
    side=[]
    tracks=[]
    with contextlib.ExitStack() as stack:
        new=stack.enter_context(encode("change.mp4"))
        comparison=stack.enter_context(encode("comparison.mp4",sound="compare.wav",height=436))
        pair=stack.enter_context(encode("backgrounds.mp4",height=360))
        for start,end in [(0,split+overlap_frames),(split,SECOND*FPS)]:
            tracking=Coat() if flux else None
            if start and tracking:
                tracking.advance_to(start,wan)
            for i in range(start,end):
                t=i/FPS
                img,mask,person,guard,key=source(t)
                after=img
                if i>=FIRST*FPS:
                    after=transformed(img,mask,person,guard,key,i,wan,tracking)
                if start and i in overlap:
                    diff=cv.absdiff(after,overlap[i])
                    seam_l1.append(int(diff.max()))
                    if diff.any():
                        raise AssertionError("Segmentens överlapp har olika pixlar.")
                    continue
                if tracking and i>=ANCHOR:
                    tracks.append(tracking.history[-1])
                if split<=i<split+overlap_frames:
                    overlap[i]=after
                if i%6==0 or i in (FIRST*FPS-1,SECOND*FPS-1):
                    before=i<FIRST*FPS
                    target=first_masks if before else second_masks
                    target.extend(edit_masks(i if before else i-FIRST*FPS,person,mask,guard))
                # Test two background replacements for >2 s through the hand occlusion.
                if 2*FPS<=i<=5*FPS:
                    # Input alpha holds hair and fingers; no color correction on subject.
                    layers=dict(person=person,garment=mask,protect=guard)
                    result=[]
                    solid=cv.threshold(person,254,255,cv.THRESH_BINARY)[1]
                    empty=cv.threshold(person,0,255,cv.THRESH_BINARY_INV)[1]
                    for bg in [hall(),winter()]:
                        candidate=compose(img,layers,{"feather":0},background=bg)
                        keep=metrics(img,candidate,solid)
                        replace=metrics(img,candidate,empty)
                        if keep["max"] or replace["mae"]<5:
                            raise AssertionError("Verifiering av miljöbyte misslyckades.")
                        backgrounds.append((keep["max"],replace["mae"]))
                        result.append(cv.resize(candidate,(640,360),interpolation=cv.INTER_AREA))
                    pair(np.hstack(result))
                if i>=FIRST*FPS:
                    new(after)
                if previous is not None:
                    side.append(round(float(np.mean(cv.absdiff(after,previous))),3))
                previous=after
                if not i%12 or i in (1,SECOND*FPS-1,FIRST*FPS,split-1,split,split+overlap_frames-1,split+overlap_frames):
                    samples.append(matte_checks(img,after,mask,person,guard,i))
                if cv.copyTo(cv.absdiff(img,after),guard).max():
                    raise AssertionError("Kontroll av skyddsmask misslyckades.")
                original=cv.resize(img,(640,360),interpolation=cv.INTER_AREA)
                edited=cv.resize(after,(640,360),interpolation=cv.INTER_AREA)
                comparison(np.vstack([header,np.hstack([original,edited])]))
                frame_count+=1
                if i in (0,61,83,98,114,121,138,151,191):
                    chart.append(cv.resize(edited,(448,252),interpolation=cv.INTER_AREA))
                if i==138 and flux:
                    save('coat-result.png',after)
                    save('coat-before.png',img)
                    save('coat-difference.png',cv.absdiff(img,after))
                    save('coat-mask.png',mask)
                if i==120:
                    save("result.png",after)
                    save("difference.png",cv.absdiff(img,after))
    if frame_count!=SECOND*FPS or len(seam_l1)!=overlap_frames:
        raise AssertionError("Fel tidslinje eller överlapp.")
    if not any(s["garment"]["mae"]>10 and s["background"]["mae"]>10 for s in samples):
        raise AssertionError("Plagget och bakgrunden byttes inte samtidigt.")
    save("frames.jpg",np.vstack([np.hstack(chart[j:j+3]) for j in (0,3,6)]))
    stats=dict(count=frame_count,maskSamples=samples,vaceFrames=len(wan),fluxFrames=len(tracks),tracking=tracks,
               protectedMax=max(x["protected"]["max"] for x in samples),
               backgroundOnly=dict(variants=2,framesEach=len(backgrounds)//2,
                                   foregroundMax=max(d[0] for d in backgrounds),
                                   backgroundMinMae=min(d[1] for d in backgrounds)),
               seam=dict(startFrame=split,overlapFrames=len(seam_l1),maxError=max(seam_l1),
                         frameMaeNearBoundary=side[split-3:split+overlap_frames+2]),
               frameMaeMedian=round(float(np.median(side)),3))
    return stats,[first_masks,second_masks]


def horizon_plate(width,height):
    """Match the center crop used by the local Wan image conditioner."""
    source=Image.fromarray(winter())
    foreground=Art()
    for x,s in [(54,475),(143,384),(197,285),(1150,400),(1263,613),(1086,243)]:
        pine(foreground,x,731,s,"ffffff")
    # Keep nearby trees in their original silhouettes. The lower 26% is the
    # pristine snow plate. Feather it into the distant tree line above it.
    yy,xx=np.mgrid[0:H,0:W]
    horizon=np.clip((yy/H-.68)/.055,0,1)
    sky=np.clip((.37-yy/H)/.24,0,1)*np.clip((np.abs(xx/W-.5)-.085)/.21,0,1)
    sky=np.maximum(sky,.44*np.clip((.14-yy/H)/.1,0,1))
    trees=cv.GaussianBlur(cv.dilate(foreground.a[:,:,3],np.ones((7,7),np.uint8)),(13,13),2.4)/255
    alpha=np.maximum(np.maximum(horizon,trees),sky*.65)
    factor=max(width/W,height/H)
    dims=(round(width/factor),round(height/factor))
    x,y=(W-dims[0])//2,(H-dims[1])//2
    return np.asarray(source.crop((x,y,x+dims[0],y+dims[1]))),alpha[y:y+dims[1],x:x+dims[0]].astype(np.float32).copy()


def scenery():
    """Retiming is explicit, never claim interpolated frames as new model output."""
    generated=next((OUT/name for name in ("winter-i2v.mp4","winter.mp4") if (OUT/name).is_file()),None)
    meta={"source":"Tecknad reservscen","file":"castle.png","native":[W,H],"frames":1}
    sequence=[]
    if generated:
        video=cv.VideoCapture(str(generated))
        try:
            n=int(video.get(cv.CAP_PROP_FRAME_COUNT))
            if not 1<=n<=1000:
                raise ValueError("Vinterfilens längd är ogiltig.")
            meta=dict(source="Wan2.2 TI2V · bild till video" if generated.name=="winter-i2v.mp4" else "Wan2.2 TI2V · text till video",
                      file=generated.name,frames=n,
                      native=[int(video.get(cv.CAP_PROP_FRAME_WIDTH)),int(video.get(cv.CAP_PROP_FRAME_HEIGHT))],
                      fps=video.get(cv.CAP_PROP_FPS))
            # Uniformly retain at most 96 frames at output rhythm.
            selected=set(np.rint(np.linspace(0,n-1,min(n,(END-SECOND)*FPS))).astype(int).tolist())
            for i in range(n):
                ok,bgr=video.read()
                if not ok:
                    raise ValueError(f"Fel vid avkodning av vinterfilm, bildruta {i}.")
                if i in selected:
                    sequence.append(cv.cvtColor(bgr,cv.COLOR_BGR2RGB))
        finally:
            video.release()
    else:
        sequence.append(winter())
    plate=None
    if generated and generated.name=="winter-i2v.mp4":
        plate,alpha=horizon_plate(*meta["native"])
        # A bright diagonal streak in the first few model frames crosses the left
        # mountain. Feather a short, localized holdout from the source painting.
        yy,xx=np.mgrid[0:plate.shape[0],0:plate.shape[1]].astype(np.float32)
        yy/=plate.shape[0]
        xx/=plate.shape[1]
        left=np.clip((.545-xx)/.08,0,1)*np.clip((yy-.165)/.12,0,1)
        streak=np.clip((.26-np.abs(yy-(.335+xx*.596)))/.08,0,1)*left
        meta["treatment"]="Originalteckning i nedersta 26 %, mjuk övergång och skyddade förgrundsgranar. Himlens yttre delar blandas med upp till 65 % original. Lokalt skydd av vänster berg under de första 0,85 s."
    nout=(END-SECOND)*FPS
    with encode("vista.mp4") as write:
        for i in range(nout):
            phase=i/(nout-1)
            idx=phase*(len(sequence)-1)
            lo=math.floor(idx)
            hi=min(lo+1,len(sequence)-1)
            mix=idx-lo
            img=cv.addWeighted(sequence[lo],1-mix,sequence[hi],mix,0)
            if plate is not None:
                img=cv.resize(img,(plate.shape[1],plate.shape[0]),interpolation=cv.INTER_CUBIC)
                blend=alpha
                if phase<.215:
                    blend=np.maximum(alpha,streak*ease((.215-phase)/.066))
                img=cv.blendLinear(img,plate,1-blend,blend)
            h,w=img.shape[:2]
            zoom=max(W/w,H/h)*(1+.065*ease(phase))
            m=np.float32([[zoom,0,W/2-zoom*w/2],[0,zoom,H/2-zoom*h/2]])
            frame=cv.warpAffine(img,m,(W,H),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT)
            frame=snow(frame,i/FPS,210,.62)
            if i==32:
                save("vista.png",frame)
            write(frame)
    return meta
