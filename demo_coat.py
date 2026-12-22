"""Motion-register the approved FLUX edit onto the synthetic actor's sweater."""

import cv2 as cv
import numpy as np

from demo_art import FPS, H, W, source
from demo_io import OUT
from render_reference import ReferenceLock

ANCHOR=120


def available():
    file=OUT/"coat-ai.png"
    anchor=OUT/"sweater.png"
    if not (file.is_file() and anchor.is_file()):
        return False
    for p in (file,anchor):
        if p.is_symlink() or p.resolve().parent!=OUT.resolve():
            raise ValueError("Referensbilden måste ligga i demomappen.")
    # Only use a guide that belongs to the exact illustrated anchor shot. A
    # replacement character, time or pose needs a different alignment.
    baseline=source(ANCHOR/FPS)[0]
    image=cv.imdecode(np.fromfile(anchor,dtype=np.uint8),cv.IMREAD_COLOR)
    return image is not None and image.shape==baseline.shape and np.mean(cv.absdiff(image,cv.cvtColor(baseline,cv.COLOR_RGB2BGR)))<4


class Coat:
    def __init__(self):
        # The delivered image is center-cropped from the model's padded canvas.
        ref=cv.imdecode(np.fromfile(OUT/"coat-ai.png",dtype=np.uint8),cv.IMREAD_COLOR)
        if ref is None or abs(ref.shape[1]/ref.shape[0]-W/H)>.01:
            raise ValueError("Rockens bildformat stämmer inte med källan.")
        self.ref=cv.resize(ref,(W,H),interpolation=cv.INTER_CUBIC)
        # Keep the new coat legible in the moonlit scene. Preserve silver and
        # white. Suppress any warm skin spill inside the reference at the neck.
        b,g,r=cv.split(self.ref)
        warm=(r.astype("f")-b>16)&(r>55)
        self.ref[warm]=(47,25,20)
        lut=np.interp(np.arange(256),[0,9,16,24,44,79,120,255],[0,8,21,35,75,106,135,255])
        self.ref=cv.LUT(self.ref,lut.astype(np.uint8))
        self.warp=ReferenceLock(self.ref)
        self.history=[]
        self.last=ANCHOR-1

    def project(self,index,img,mask,guard,wan):
        if index!=self.last+1:
            raise ValueError("Rockens rörelse måste följas bildruta för bildruta.")
        self.last=index
        src=cv.cvtColor(img,cv.COLOR_RGB2BGR)
        allowed=mask.copy()
        allowed[guard>0]=0
        # Neutral shadow inferred from the sweater's luminance is used only
        # where no VACE frame or supported correspondence is available.
        if wan and 108<=index<125:
            fallback=cv.cvtColor(cv.resize(wan[index-108],(W,H),interpolation=cv.INTER_CUBIC),cv.COLOR_RGB2BGR)
        else:
            shade=np.clip(cv.cvtColor(src,cv.COLOR_BGR2GRAY).astype(np.float32)/121,.6,1.3)
            fallback=(shade[:,:,None]*np.float32([75,36,28])).astype(np.uint8)
        detail=self.warp.apply(src,allowed,fallback)
        # The scene is a cel animation. Preserve a crisply defined navy field
        # from the motion-compensated guide, retaining a little video texture.
        outfit=cv.addWeighted(self.warp.guide,.92,detail,.08,0)
        if cv.copyTo(cv.absdiff(outfit,src),cv.compare(allowed,0,cv.CMP_EQ)).max():
            raise AssertionError("Referenslåsningen ändrade en pixel utanför plaggmasken.")
        self.history.append(dict(frame=index,confidence=round(self.warp.confidence,4),
                                 protectedMax=0,garmentPixels=cv.countNonZero(allowed)))
        return cv.cvtColor(outfit,cv.COLOR_BGR2RGB)

    def advance_to(self,frame,wan):
        # Replay the same history independently across a render boundary. The
        # new window is able to reproduce every pixel of the overlap.
        for index in range(self.last+1,frame):
            img,mask,_,guard,_=source(index/FPS)
            self.project(index,img,mask,guard,wan)


def button_check():
    """Measure two bright details below the lapels in the decoded second shot.

    This is specific to the approved 720p composition. A count of two cannot
    establish garment quality or temporal consistency on other footage.
    """
    cap=cv.VideoCapture(str(OUT/"change.mp4"))
    rows=[]
    try:
        for i in range(120):
            ok,frame=cap.read()
            if not ok:
                raise ValueError(f"Underlag för knappkontrollen saknas i ruta {i}.")
            if i+72<126:
                continue
            crop=cv.cvtColor(frame[550:705,415:748],cv.COLOR_BGR2GRAY)
            binary=cv.threshold(crop,124,255,cv.THRESH_BINARY)[1]
            _,_,stats,centers=cv.connectedComponentsWithStats(binary,8)
            points=sorted([(round(float(x)+415,1),round(float(y)+550,1),int(area))
                for (_,_,width,height,area),(x,y) in zip(stats[1:],centers[1:])
                if 180<area<1370 and 11<width<44 and 11<height<44])
            rows.append(dict(frame=i+72,details=points))
    finally:
        cap.release()
    matches=sum(len(row["details"])==2 for row in rows)
    distance=None
    if matches==len(rows):
        positions=np.array([row["details"] for row in rows])[:,:,:2]
        distance=round(float(np.linalg.norm(np.diff(positions,axis=0),axis=-1).max()),3)
    return dict(frames=len(rows),detectedPair=matches,maxStepPixels=distance,samples=rows)
