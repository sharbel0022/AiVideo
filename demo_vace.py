"""Recompose a raw Wan VACE test using Filmverkstan's real garment compositor.

Usage: python demo_vace.py after trial.demo("vace", ...).
A successful result here means the mask, timing and edit were applied, not that
the model visually generated any particular desired garment.
"""
import contextlib
import hashlib
import json
from pathlib import Path

import cv2 as cv
import numpy as np

from demo_art import FPS, H, W, source
from demo_edit import chart_header, metrics
from demo_io import HOME, OUT, PROBE, encode, ffargs, run, save
from render_masks import compose


def digest(path:Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read_frames(path:Path,offset=0):
    capture=cv.VideoCapture(str(path))
    try:
        if not capture.isOpened() or abs(capture.get(cv.CAP_PROP_FPS)-FPS)>.001:
            raise ValueError(f"{path.name} måste innehålla {FPS} bilder per sekund.")
        if offset:
            capture.set(cv.CAP_PROP_POS_FRAMES,offset)
        while True:
            ok,frame=capture.read()
            if not ok:
                return
            yield cv.cvtColor(frame,cv.COLOR_BGR2RGB)
    finally:
        capture.release()


def check_media(path:Path,n:int):
    data=json.loads(run([str(PROBE),"-v","error","-select_streams","v:0","-show_streams","-of","json",str(path)]))["streams"][0]
    if int(data["nb_frames"])!=n or data["avg_frame_rate"]!="24/1" or abs(float(data["duration"])-n/FPS)>1/FPS:
        raise AssertionError(f"Felaktig videolängd för {path.name}.")
    run(ffargs()+["-xerror","-i",str(path),"-f","null","-"])


def test_composition():
    raw=OUT/"vace-raw.mp4"
    report=HOME/"reports"/"vace-raw.json"
    if not raw.is_file() or not report.is_file():
        raise FileNotFoundError("Kör först det lokala VACE-provet med källfilm och plaggmask.")
    info=json.loads(report.read_text(encoding="utf-8-sig"))
    n=int(info["frames"])
    offset=round(float(info["start"])*FPS)
    if info["kind"]!="vace" or not 1<=n<=192 or not 0<=offset<=192-n:
        raise ValueError("Felaktig VACE-rapport eller tidsintervall.")
    checks=[]
    contact=[]
    steps=[]
    prior=None
    header=chart_header("Wan VACE · enbart plaggmask")
    with contextlib.ExitStack() as stack:
        def video(name,at=0):
            return stack.enter_context(contextlib.closing(read_frames(OUT/name,at)))
        old=video("original.mp4",offset)
        new=video("vace-raw.mp4")
        mask=video("mask.mp4",offset)
        protect=video("protect.mp4",offset)
        result=stack.enter_context(encode("vace.mp4"))
        comparison=stack.enter_context(encode("vace-compare.mp4",height=436))
        for i in range(n):
            before=next(old)
            prediction=next(new)
            if prediction.shape[:2]!=(info["height"],info["width"]):
                raise ValueError("Rapporten matchar inte VACE-resultatets storlek.")
            restored=cv.resize(prediction,(W,H),interpolation=cv.INTER_CUBIC)
            allowed=cv.threshold(next(mask)[:,:,0],127,255,cv.THRESH_BINARY)[1]
            safe=cv.threshold(next(protect)[:,:,0],127,255,cv.THRESH_BINARY)[1]
            # Intersect decoded masks with the exact source mattes. This also protects
            # antialiased boundary pixels even after the model's lossy mask transport.
            _,garment,person,guard,_=source((offset+i)/FPS)
            safe=cv.bitwise_or(safe,cv.threshold(guard,0,255,cv.THRESH_BINARY)[1])
            allowed=cv.bitwise_and(allowed,cv.threshold(garment,127,255,cv.THRESH_BINARY)[1])
            allowed[safe!=0]=0
            masks=dict(person=person,garment=allowed,protect=safe)
            # No pixel outside the white mask may change. compose() is channel
            # symmetric for an externally supplied garment without color correction.
            after=compose(before,masks,{"feather":0},garment=restored)
            inner=cv.erode(allowed,np.ones((9,9),np.uint8))
            outside=cv.bitwise_not(allowed)
            changed=metrics(before,after,inner)
            guard_delta=metrics(before,after,safe)
            outer=metrics(before,after,outside)
            blue=float(np.mean((after[:,:,2]>after[:,:,0])[inner>0]))
            if outer["max"] or guard_delta["max"] or changed["mae"]<1:
                raise AssertionError(f"Felaktig maskpolaritetskontroll i ruta {i}.")
            checks.append(dict(frame=i,sourceFrame=offset+i,garment=changed,protect=guard_delta,
                               outside=outer,blueOverRed=round(blue,4)))
            if prior is not None:
                shared=cv.bitwise_and(inner,prior[1])
                steps.append(metrics(prior[0],after,shared)["mae"])
            prior=after,inner
            result(after)
            comparison(np.vstack([header,np.hstack([cv.resize(img,(640,360),interpolation=cv.INTER_AREA) for img in (before,after)])]))
            if i in (0,n//2,n-1):
                row=np.hstack([cv.resize(img,(448,252),interpolation=cv.INTER_AREA) for img in (before,restored,after)])
                contact.append(row)
            if i==n//2:
                for kind,img in [("before",before),("raw",restored),("after",after),
                                 ("mask",allowed),("protect",safe),("difference",cv.absdiff(before,after))]:
                    save(f"vace-{kind}.png",img)
        if next(new,None) is not None:
            raise AssertionError("VACE innehåller fler bildrutor än rapporterat.")
    for name in ("vace.mp4","vace-compare.mp4"):
        check_media(OUT/name,n)
    save("vace-contact.jpg",np.vstack(contact))
    summary=dict(model="Wan2.1 VACE 1.3B",source="original.mp4",input="vace-raw.mp4",
                 generated=[info["width"],info["height"]],export=[W,H],frames=n,
                 startFrame=offset,fps=FPS,duration=round(n/FPS,6),reference=bool(info["reference"]),
                 seconds=info["seconds"],outsideMax=max(c["outside"]["max"] for c in checks),
                 protectedMax=max(c["protect"]["max"] for c in checks),
                 garmentMeanAbsError=round(float(np.mean([c["garment"]["mae"] for c in checks])),4),
                 consecutiveGarmentMae=steps,motionCompensated=False,checks=checks,
                 rawSha256=digest(raw))
    (OUT/"vace-verify.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k!="checks"}))


def available():
    check=OUT/"vace-verify.json"
    raw=OUT/"vace-raw.mp4"
    if not check.is_file() or not raw.is_file():
        return None
    status=json.loads(check.read_text(encoding="utf-8"))
    if (status.get("rawSha256")!=digest(raw) or status.get("protectedMax")!=0 or
            status.get("outsideMax")!=0 or status.get("frames")!=17 or status.get("startFrame")!=108):
        return None
    return status


if __name__=="__main__":
    cv.setNumThreads(2)
    test_composition()
