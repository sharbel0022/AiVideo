"""Masks use source display coordinates, before camera movement or output crop."""
from __future__ import annotations

import bisect
import math
import re
from collections import defaultdict
from functools import lru_cache

import cv2 as cv
import numpy as np

BASE_LAYERS = ("person", "garment", "protect")
GUARDS = ("protect", "face", "hair", "hands", "skin", "foreground_objects")
LAYERS = ("person", "garment", *GUARDS, "background")


def protection(masks: dict[str, np.ndarray]) -> np.ndarray:
    """Combine manual guards without modifying their individual editable masks."""
    result = masks["protect"].copy()
    for layer in GUARDS[1:]:
        if layer in masks:
            cv.bitwise_or(result, masks[layer], dst=result)
    return result
ERASERS = ("erase", "negative")
TOOLS = (*ERASERS, "brush", "box", "positive", "polygon")


def number(x, low: float, high: float, field: str = "värde") -> float:
    if isinstance(x, bool) or not isinstance(x, (float, int)) or not low <= x <= high:
        raise ValueError(f"Ogiltigt {field}. Ange ett tal mellan {low:g} och {high:g}.")
    return float(x)


def valid_size(width: int, height: int) -> None:
    if (type(width) is not int or type(height) is not int or
            min(width,height)<1 or max(width,height)>8192 or width*height>16_777_216):
        raise ValueError("Bildstorleken ligger utanför det stödda intervallet.")


def paint(dst: np.ndarray, tool: str, points: np.ndarray, radius: float):
    h,w = dst.shape
    xy = np.rint(points * [w,h]).clip(0, [w-1,h-1]).astype(np.int32)
    color = 0 if tool in ERASERS else 255
    if tool == "box":
        cv.rectangle(dst, xy[0], xy[-1], color, -1)
    elif tool == "polygon" and len(xy) >= 3:
        cv.fillPoly(dst, [xy], color)
    else:
        r = max(1, round(w * radius))
        cv.polylines(dst,[xy],False,color,2*r)
        cv.circle(dst,xy[0],r,color,-1)
        cv.circle(dst,xy[-1],r,color,-1)


def _distance(canvas: np.ndarray) -> np.ndarray:
    return cv.distanceTransform(canvas,cv.DIST_L2,3) - cv.distanceTransform(255-canvas,cv.DIST_L2,3)


class Masks:
    """Index per layer once. Interpolate corresponding paths or use signed distance
    fields after aligning centroids when path topologies differ."""
    def __init__(self, shot: dict, width: int, height: int):
        valid_size(width,height)
        self.w,self.h = width,height
        self.data = {layer:defaultdict(list) for layer in LAYERS}
        strokes = shot.get("masks") or []
        if not isinstance(strokes,list) or len(strokes)>50000:
            raise ValueError("För många markeringar i ett klipp.")
        budget = 1_500_000
        for stroke in strokes:
            layer, tool = stroke["layer"], stroke["type"]
            frame = stroke["frame"]
            points = stroke["points"]
            if layer not in LAYERS or tool not in TOOLS or type(frame) is not int or frame<0:
                raise ValueError("Fel lager, bildrutenummer eller maskverktyg.")
            if not isinstance(points,list) or not 1<=len(points)<=min(budget,100_000):
                raise ValueError("Masken har fel antal punkter.")
            budget -= len(points)
            xy = np.asarray(points,dtype=np.float32)
            if xy.shape != (len(points),2) or not ((xy>=0)&(xy<=1)).all():
                raise ValueError("Maskkoordinater måste vara mellan 0 och 1.")
            r = number(stroke.get("radius",.02),0,1,"penselradie")
            self.data[layer][frame].append((tool,xy,r))
        self.frames = {layer:sorted(d) for layer,d in self.data.items()}

    def _raster(self, layer: str, frame: int) -> np.ndarray:
        dst = np.zeros((self.h,self.w),np.uint8)
        commands = self.data[layer][frame]
        if all(c[0] in ERASERS for c in commands):
            # A correction on a held keyframe starts on the last positive mask.
            frames = self.frames[layer]
            idx = bisect.bisect_left(frames,frame)-1
            while idx >= 0:
                if any(c[0] not in ERASERS for c in self.data[layer][frames[idx]]):
                    for key in frames[idx:bisect.bisect_left(frames,frame)]:
                        for cmd in self.data[layer][key]:
                            paint(dst,*cmd)
                    break
                idx -= 1
        for cmd in commands:
            paint(dst,*cmd)
        return dst

    def layer(self, layer: str, frame: int) -> np.ndarray:
        keys = self.frames[layer]
        if not keys:
            return np.zeros((self.h,self.w),np.uint8)
        i = bisect.bisect_right(keys,frame)
        if i==0 or i==len(keys) or frame==keys[i-1]:
            return self._raster(layer,keys[max(0,i-1)])
        left,right = keys[i-1],keys[i]
        t = (frame-left)/(right-left)
        a,b = self.data[layer][left],self.data[layer][right]
        if (len(a)==len(b) and any(x[0] not in ERASERS for x in a)
                and all(x[0]==y[0] and x[1].shape==y[1].shape for x,y in zip(a,b))):
            dst = np.zeros((self.h,self.w),np.uint8)
            for x,y in zip(a,b):
                paint(dst,x[0],x[1]*(1-t)+y[1]*t,x[2]*(1-t)+y[2]*t)
            return dst
        first,second = self._raster(layer,left),self._raster(layer,right)
        if not first.any() or not second.any():
            return first if t<.5 else second
        def center(image):
            m = cv.moments(image,True)
            return np.array([m["m10"],m["m01"]])/m["m00"]
        shift = center(second)-center(first)
        def move(src,offset):
            mat = np.eye(2,3,dtype=np.float32)
            mat[:,2] = shift*offset
            return cv.warpAffine(src,mat,(self.w,self.h),flags=cv.INTER_NEAREST)
        signed = cv.addWeighted(_distance(move(first,t)),1-t,_distance(move(second,t-1)),t,0.)
        return cv.compare(signed,0,cv.CMP_GT)

    def at(self, frame: int) -> dict[str,np.ndarray]:
        # Preserve the legacy three-key API and avoid allocating inactive layers.
        return {key:self.layer(key,frame) for key in LAYERS
                if key in BASE_LAYERS or self.frames[key]}


def mask_frame(shot: dict, frame: int, width: int, height: int) -> dict[str,np.ndarray]:
    return Masks(shot,width,height).at(frame)


def _soften(alpha,px):
    if px<=0:
        return alpha
    if px>12 and min(alpha.shape[:2])>8:
        # A two-pass pyramid avoids quadratic kernel cost for large feather radii.
        h,w = alpha.shape[:2]
        factor = min(px/10,max(1,min(h,w)/4))
        small = cv.resize(alpha,(max(1,round(w/factor)),max(1,round(h/factor))),interpolation=cv.INTER_AREA)
        return cv.resize(cv.GaussianBlur(small,(0,0),px/(2*factor)),(w,h),interpolation=cv.INTER_LINEAR)
    return cv.GaussianBlur(alpha,(0,0),px/2)


def _edge_matte(image:np.ndarray, hard:np.ndarray, soft:np.ndarray, softness:float) -> np.ndarray:
    """Refine the trimap band with a local linear luma guide, in source space."""
    if softness <= 0 or min(hard.shape)<3:
        return soft
    radius = min(16,max(2,round(softness)))
    size = 2*radius+1
    def mean(a):
        return cv.blur(a,(size,size))
    guide = cv.cvtColor(image,cv.COLOR_BGR2GRAY).astype(np.float32)/255
    target = hard.astype(np.float32)/255
    light = mean(guide)
    coverage = mean(target)
    variance = mean(guide*guide)-light*light
    covariance = mean(guide*target)-light*coverage
    slope = covariance/(variance+.0025)
    guided = mean(slope)*guide+mean(coverage-slope*light)
    # Low-contrast bands retain the original feather. Never modify regions
    # outside the trimap even if the image has strong interior textures.
    weight = np.clip(variance*35,0,.8)
    weight[(soft<=0)|(soft>=1)] = 0
    return np.clip(soft+weight*(guided-soft),0,1)


def garment_mask(masks: dict, edit: dict) -> np.ndarray:
    g = masks["garment"].copy()
    margin = round(number(edit.get("margin",0),-500,500,"marginal"))
    if margin:
        size = 2*abs(margin)+1
        g = (cv.dilate if margin>0 else cv.erode)(g,np.ones((size,size),np.uint8))
    alpha = _soften(g,number(edit.get("feather",0),0,250,"mjukhet"))
    alpha[protection(masks)>0] = 0
    return alpha


def edit_mask(shot: dict, frame: int, width: int, height: int) -> np.ndarray:
    return garment_mask(mask_frame(shot,frame,width,height),shot.get("edit") or {})


def _mix(a,b,mask):
    return cv.blendLinear(a,b,1-mask,mask)


def _dye(img:np.ndarray,color:str) -> np.ndarray:
    if not isinstance(color,str) or not re.fullmatch("#[0-9a-fA-F]{6}",color):
        raise ValueError("Färgen ska ha formatet #RRGGBB.")
    # Keep local luminance variations for seams, creases, and specular highlights.
    dye = np.frombuffer(bytes.fromhex(color[1:]),np.uint8)[::-1].astype(np.float32)
    levels = np.arange(256,dtype=np.float32)[:,None]
    lut = (levels/135)**.84*dye + np.maximum(0,(levels-190))*.7
    return lut.clip(0,255).astype(np.uint8)[cv.cvtColor(img,cv.COLOR_BGR2GRAY)]


def compose(source: np.ndarray, masks: dict[str,np.ndarray], edit:dict,
            background:np.ndarray|None=None, garment:np.ndarray|None=None) -> np.ndarray:
    """BGR8 in, BGR8 out. Protected pixels are copied last without rounding."""
    dst = source.copy()
    if background is not None:
        person = masks["person"]
        if "background" in masks:
            # Positive background strokes limit the replacement to that region.
            # Manually marked foreground always wins at overlaps.
            person = cv.max(person, cv.bitwise_not(masks["background"]))
        elif not person.any():
            raise ValueError("Markera personen eller bakgrunden före miljöbytet.")
        softness = number(edit.get("feather",2),0,250,"mjukhet")
        alpha = _soften(person,softness).astype(np.float32)/255
        if edit.get("identityLock"):
            alpha = _edge_matte(source,person,alpha,softness)
        foreground = source
        bg = _soften(background,number(edit.get("blur",0),0,250,"oskärpa"))
        if edit.get("match"):
            # Only nudge the new background to retain strict original pixels.
            shift = (np.array(cv.mean(source,mask=person)[:3])-np.array(cv.mean(bg)[:3]))*.28
            bg = cv.add(bg,tuple(map(float,shift)))
        if edit.get("shadow"):
            h,w = alpha.shape
            cast = cv.warpAffine(alpha,np.float32([[1,0,w*.009],[0,1,h*.025]]),(w,h))
            cast = cv.GaussianBlur(cast,(0,0),max(1,h*.013))
            bg = cv.multiply(bg,cv.cvtColor(1-.35*cast,cv.COLOR_GRAY2BGR),dtype=cv.CV_8U)
        spill = number(edit.get("spill",0),0,1,"kantspill")
        if spill:
            # Desaturate a narrow band, leaving hair highlights and interior untouched.
            band = cv.morphologyEx(person,cv.MORPH_GRADIENT,np.ones((5,5),np.uint8))
            gray = cv.cvtColor(cv.cvtColor(source,cv.COLOR_BGR2GRAY),cv.COLOR_GRAY2BGR)
            foreground = _mix(source,gray,band.astype(np.float32)*(spill/255))
        dst = _mix(bg,foreground,alpha)
    if garment is not None or edit.get("color"):
        if not masks["garment"].any():
            raise ValueError("Markera plagget före klädbytet.")
        allowed = garment_mask(masks,edit)
        fabric = garment if garment is not None else _dye(source,edit["color"])
        dst = _mix(dst,fabric,allowed.astype(np.float32)/255)
    cv.copyTo(source,protection(masks),dst)
    return dst


@lru_cache(maxsize=2)
def _falloff(w,h):
    y,x = np.ogrid[-1:1:complex(h),-1:1:complex(w)]
    return np.minimum(1,(x*x+y*y)**1.4*.52).astype(np.float32)


def finish(image:np.ndarray,shot:dict,time:float,index:int,protect:np.ndarray|None=None) -> np.ndarray:
    """Color/effect controls, then intentional digital camera framing."""
    edit = shot.get("edit") or {}
    h,w = image.shape[:2]
    frame = image
    contrast = number(edit.get("contrast",1),0,3,"kontrast")
    brightness = number(edit.get("brightness",0),-1,1,"ljusstyrka")
    saturation = number(edit.get("saturation",1),0,3,"mättnad")
    if contrast!=1 or brightness!=0:
        frame = cv.addWeighted(frame,contrast,frame,0,brightness*255+128*(1-contrast))
    if saturation!=1:
        gray = cv.cvtColor(cv.cvtColor(frame,cv.COLOR_BGR2GRAY),cv.COLOR_GRAY2BGR)
        frame = cv.addWeighted(frame,saturation,gray,1-saturation,0)
    effect = edit.get("effect")
    power = number(edit.get("strength",.4),0,1,"effektstyrka")
    seed = int(shot.get("seed",0)) % (2**32)
    if power and effect=="grain":
        noise = np.random.default_rng(seed+index).normal(0,16*power,(h,w)).astype(np.float32)
        frame = cv.add(frame,cv.cvtColor(noise,cv.COLOR_GRAY2BGR),dtype=cv.CV_8U)
    elif power and effect=="vignette":
        frame = cv.multiply(frame,cv.cvtColor(1-_falloff(w,h)*power,cv.COLOR_GRAY2BGR),dtype=cv.CV_8U)
    elif power and effect=="mist":
        rng = np.random.default_rng(seed)
        haze = cv.resize(rng.uniform(.22,.74,(5,8)).astype(np.float32),(w,h),interpolation=cv.INTER_CUBIC)
        haze = cv.warpAffine(haze,np.float32([[1,0,time*w*.018],[0,1,0]]),(w,h),borderMode=cv.BORDER_REFLECT)
        frame = _mix(frame,np.full_like(frame,[255,249,245]),haze*power)
    elif power and effect=="rain":
        rain = np.zeros((h,w),np.uint8)
        x,y,v = np.random.default_rng(seed).random((3,round(850*power)))
        for xx,yy,velocity in zip(x,y,v+.8):
            left = int((xx-time*.14*velocity)%1*w)
            top = int((yy+time*velocity)%1*h)
            cv.line(rain,(left,top),(left+int(w*.002),top-int(h*.023)),int(28*velocity),1,cv.LINE_AA)
        frame = cv.add(frame,cv.cvtColor(rain,cv.COLOR_GRAY2BGR))
    if protect is not None and frame is not image:
        cv.copyTo(image,protect,frame)
    return camera(frame,shot,time)


def camera(frame:np.ndarray, shot:dict, time:float) -> np.ndarray:
    """Use exactly the same geometry for the output and the protected original."""
    h,w = frame.shape[:2]
    edit = shot.get("edit") or {}
    u = min(1,time/shot["duration"])
    choice = shot.get("camera","")
    keys = sorted(edit.get("keyframes") or [],key=lambda k:k["time"])
    if keys:
        times = [number(k["time"],0,86400,"tid") for k in keys]
        def param(key,lo,hi):
            return float(np.interp(time,times,[number(k[key],lo,hi,key) for k in keys]))
        x,y,z = param("x",-1,1),param("y",-1,1),param("zoom",1,32)
    elif choice=="pan":
        x,y,z = u*2-1,0,1.14
    elif choice=="tilt":
        x,y,z = 0,1-u*2,1.14
    elif choice=="zoom":
        x,y,z = 0,0,1+.16*u*u*(3-2*u)
    elif choice=="shake":
        x,y,z = .22*math.sin(time*29),.3*math.sin(time*18+.2),1.03
    else:
        return frame
    return cv.warpAffine(frame,np.float32([[z,0,(1-z)*w*(1+x)/2],[0,z,(1-z)*h*(1+y)/2]]),
                         (w,h),borderMode=cv.BORDER_REPLICATE)
