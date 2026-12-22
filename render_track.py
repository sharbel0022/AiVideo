"""Bidirectional local motion tracking with a confidence check and bounded writes."""
from __future__ import annotations

import math
from collections import defaultdict
import cv2 as cv
import numpy as np

from render_masks import ERASERS, Masks, number, paint
from render_media import Library, Reader, Ramp


def _motion(before,after,mask):
    features = cv.goodFeaturesToTrack(before,100,.012,4,mask=cv.dilate(mask,np.ones((7,7),np.uint8)))
    fallback = np.eye(2,3,dtype=np.float32)
    if features is None:
        return fallback,True
    new,forward,err = cv.calcOpticalFlowPyrLK(before,after,features,None,winSize=(23,23))
    back,reverse,_ = cv.calcOpticalFlowPyrLK(after,before,new,None,winSize=(23,23))
    valid = (forward.ravel()>0)&(reverse.ravel()>0)&(np.linalg.norm(back-features,axis=2).ravel()<2)&(err.ravel()<35)
    if not valid.any():
        return fallback,True
    orig,dest = features[valid,0],new[valid,0]
    risk = valid.mean()<.55 or len(orig)<3 or np.median(np.linalg.norm(dest-orig,axis=1))>.055*before.shape[1]
    if len(orig)>=4:
        matrix,inliers = cv.estimateAffinePartial2D(orig,dest,method=cv.RANSAC,ransacReprojThreshold=2.)
        if matrix is not None and .83<np.linalg.det(matrix[:,:2])<1.2:
            return matrix,risk or inliers.mean()<.58
    fallback[:,2] = np.median(dest-orig,axis=0)
    return fallback,risk


def track(params:dict, library:Library, progress):
    shot,fps = params["shot"],params["fps"]
    ramp = Ramp.from_shot(shot)
    if fps not in (24,25,30):
        raise ValueError("Välj 24, 25 eller 30 bilder per sekund.")
    stop = math.ceil(ramp.duration*fps)-1
    first = int(number(params["from"],0,stop,"startbild"))
    last = int(number(params["to"],0,stop,"slutbild"))
    media = library.get(shot.get("sourceAssetId")).visual()
    w,h = media.scaled(720,540,"contain")
    indexed = Masks(shot,w,h)
    masks = indexed.at(first)
    if not any(img.any() for img in masks.values()):
        raise ValueError("Markera ett område på startbilden innan du spårar.")
    original = shot.get("masks") or []
    corrections = defaultdict(lambda: defaultdict(list))
    for cmd in original:
        corrections[cmd["frame"]][cmd["layer"]].append(cmd)
    commands = []
    for layer in masks:
        selected = [cmd for cmd in original if cmd["frame"]==first and cmd["layer"]==layer]
        if selected and any(cmd["type"] not in ("erase","negative") for cmd in selected):
            commands.extend(selected)
        elif masks[layer].any():
            shapes,_ = cv.findContours(masks[layer],cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
            for path in shapes:
                points = cv.approxPolyDP(path,1.,True).reshape(-1,2)
                if len(points)>=3:
                    commands.append(dict(frame=first,type="polygon",points=(points/[w,h]).tolist(),radius=.01,layer=layer))
    if not commands:
        raise ValueError("Markeringen är för liten för en automatisk spårning.")
    result = [cmd for cmd in original if cmd["frame"]<min(first,last) or cmd["frame"]>max(first,last)]
    steps = abs(first-last)
    sign = 1 if last>=first else -1
    paths = sum(len(c["points"]) for c in commands)
    interval = max(1,math.ceil((steps+1)*len(commands)/24000),math.ceil((steps+1)*paths/400000))
    risk = []
    offset = number(shot.get("sourceIn",0),0,14400,"inpunkt")
    with Reader(media,(w,h),fps) as reader:
        prior = None
        for i in range(steps+1):
            index = first+i*sign
            bgr = reader.at(round((offset+ramp.source(index/fps))*fps))
            gray = cv.cvtColor(bgr,cv.COLOR_BGR2GRAY)
            if prior is not None:
                mat = {}
                risky = cv.mean(cv.absdiff(prior,gray))[0]>48
                for layer,mask in masks.items():
                    if mask.any():
                        mat[layer],flag = _motion(prior,gray,mask)
                        risky |= flag
                        masks[layer] = cv.warpAffine(mask,mat[layer],(w,h),flags=cv.INTER_NEAREST)
                if risky:
                    risk.append(index)
                moved = []
                for cmd in commands:
                    matrix = mat.get(cmd["layer"],np.eye(2,3))
                    xy = np.array(cmd["points"])*[w,h]
                    warped = (xy@matrix[:,:2].T+matrix[:,2])/[w,h]
                    moved.append(dict(cmd,frame=index,points=np.clip(warped,0.,1.).round(6).tolist()))
                # Existing positive keyframes reset tracking for that layer.
                # A negative-only correction cuts out the moving shape.
                for layer, edits in corrections.get(index,{}).items():
                    if any(e["type"] not in ERASERS for e in edits):
                        moved = [m for m in moved if m["layer"]!=layer]
                        masks[layer] = indexed.layer(layer,index)
                    else:
                        for tool,points,radius in indexed.data[layer][index]:
                            paint(masks[layer], tool, points, radius)
                    moved.extend(edits)
                commands = moved
            if (i%interval)==0 or i==steps or index in corrections:
                result.extend(commands)
            prior = gray
            if i%4==0 or i==steps:
                progress((i+1)/(steps+1),f"Spårar markeringar • bild {index+1}")
    if len(result)>30000:
        raise ValueError("För många nyckelbilder. Dela upp spårningen i kortare klipp.")
    return {"masks":sorted(result,key=lambda x:x["frame"]),"riskFrames":risk,
            "metrics":{"frames":steps+1,"uncertain":len(risk),"model":"OpenCV pyramidal LK"}}
