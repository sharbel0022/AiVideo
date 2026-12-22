"""Reference transport tests. Optional local VACE test uses only generated demo fixtures."""
from __future__ import annotations

import json
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from render_reference import ReferenceLock
from render_media import HOME, Library, Reader, pipe


def test_transport_and_occlusion():
    # Patterned red source, independently generated blue cloth and a silver button.
    rng=np.random.default_rng(42)
    original=np.full((120,220,3),[44,54,24],np.uint8)
    original[25:100,18:119]=rng.integers([17,35,135],[55,95,215],(75,101,3),dtype=np.uint8)
    fabric=np.full_like(original,[98,41,12])
    alpha=np.zeros(original.shape[:2],np.uint8)
    alpha[25:100,18:119]=255
    guide=original.copy()
    guide[alpha>0]=[153,79,31]
    cv.circle(guide,(51,70),7,(240,247,254),-1)
    lock=ReferenceLock(guide)
    for i in range(10):
        x=i*4
        before=np.roll(original,x,1)
        mask=np.roll(alpha,x,1)
        if i in (3,4,5):
            mask[60:80,40+x:70+x]=0
            before[60:80,40+x:70+x]=[100,160,230]
        final=lock.apply(before,mask,fabric)
        assert np.array_equal(final[mask==0],before[mask==0])
        assert np.array_equal(lock.guide[mask==0],before[mask==0])
        if i not in (3,4,5):
            assert final[70,51+x].mean()>170
            assert np.linalg.norm(np.array([51+x,70])-np.array(np.where(final[:,:,0]>190)[::-1]).mean(axis=1))<2
        assert np.mean(cv.absdiff(final,fabric)[mask>0])>3
        assert np.mean(cv.absdiff(final,np.roll(guide,x,1))[mask>0])>3
        assert .05<lock.reference_weight<.95


def test_empty_mask_and_scene_change():
    alpha=np.full((72,128),255,np.uint8)
    original=np.full((72,128,3),50,np.uint8)
    guide=np.full_like(original,220)
    generated=np.full_like(original,72)
    lock=ReferenceLock(guide)
    lock.apply(original,alpha,generated)
    assert np.array_equal(lock.apply(original,alpha*0,generated),original)
    after=lock.apply(np.full_like(original,245),alpha,generated)
    assert lock.confidence<.1
    assert np.max(cv.absdiff(after,generated))<4


def test_approved_colour_and_protection():
    original=np.full((120,220,3),[42,55,147],np.uint8)
    guide=np.full_like(original,[90,35,12])
    generated=np.full_like(original,[27,94,199])
    mask=np.full(original.shape[:2],255,np.uint8)
    mask[40:80,40:110]=0
    lock=ReferenceLock(guide)
    for i in range(3):
        final=lock.approved(original,mask,generated)
        assert np.array_equal(final[mask==0],original[mask==0])
        assert int(final[15,150,0])-int(final[15,150,2])>40
        assert .80<lock.reference_weight<1

def test_alignment_required():
    orig=np.zeros((80,160,3),np.uint8)
    alpha=np.zeros((80,160),np.uint8)
    lock=ReferenceLock(orig)
    with pytest.raises(ValueError):
        lock.apply(orig,alpha[:70],orig)
    with pytest.raises(ValueError):
        lock.apply(orig[:,:,0],alpha,orig)


def test_full_size_and_soft_alpha():
    original=np.zeros((320,640,3),np.uint8)
    original[35:270,35:380]=[44,63,134]
    reference=original.copy()
    reference[35:270,35:380]=[105,68,31]
    cv.circle(reference,(156,154),12,(255,255,255),-1)
    generated=np.full_like(original,[90,60,35])
    mask=np.zeros(original.shape[:2],dtype=np.uint8)
    mask[35:270,35:380]=255
    lock=ReferenceLock(reference)
    lock.apply(original,mask,generated)
    for i in [3,6,9,12]:
        rgb=np.roll(original,i,axis=1)
        alpha=np.roll(mask,i,axis=1)
        alpha[:,35+i:45+i]=32
        edited=lock.apply(rgb,alpha,generated)
        assert np.all(edited[154,156+i]>180)
        assert cv.absdiff(edited,rgb)[alpha==32].max()<=32


def actual(output:Path|None=None):
    """Frame 120 of Filmverkstan's own demo is the approved wardrobe keyframe."""
    demo = HOME/"exports"/"demo"
    clip = HOME/"reports"/"coat"/"plagg.mp4"
    approved = demo/"reference.png"
    files = {"source":demo/"original.mp4","mask":demo/"mask.mp4","guard":demo/"protect.mp4","wan":clip}
    if not all(p.is_file() for p in [approved,*files.values()]):
        pytest.skip("Lokala VACE-provklippet är inte skapat i denna installation.")
    library=Library(files)
    info=library.get("wan").info
    w,h=info["width"],info["height"]
    fps=round(info["fps"])
    count=round(info["duration"]*fps)
    ref=cv.resize(cv.imdecode(np.fromfile(approved,dtype=np.uint8),cv.IMREAD_COLOR),(w,h),interpolation=cv.INTER_AREA)
    lock=ReferenceLock(ref)
    samples=[]
    records=[]
    with ExitStack() as stack:
        readers={k:stack.enter_context(Reader(library.get(k),(w,h),fps)) for k in files}
        if output:
            output.mkdir(exist_ok=True,parents=True)
            sink=stack.enter_context(pipe(["-f","rawvideo","-pix_fmt","bgr24","-s",f"{w}x{h}","-framerate",fps,
                "-i","pipe:0","-c:v","libx264","-crf",14,"-preset","veryfast","-pix_fmt","yuv420p",
                "-movflags","+faststart",output/"transfer.mp4"],writing=True))
        for i in range(count):
            frame=120+i
            source=readers["source"].at(frame)
            alpha=cv.cvtColor(readers["mask"].at(frame),cv.COLOR_BGR2GRAY)
            protect=cv.cvtColor(readers["guard"].at(frame),cv.COLOR_BGR2GRAY)
            alpha[alpha<18]=0
            alpha[protect>10]=0
            generated=readers["wan"].at(i)
            start=time.perf_counter()
            result=lock.apply(source,alpha,generated)
            duration=time.perf_counter()-start
            if output:
                sink.write(result.data)
            dr=cv.absdiff(result,source)
            assert np.max(dr[alpha==0])==0
            assert np.max(dr[protect>10])==0
            area=alpha>127
            diff=cv.absdiff(result,generated)
            assert diff[area].mean()>1
            if i in {0,1,7,13,16,17,23,count-1}:
                samples.append(np.hstack((generated,result,lock.guide)))
            records.append(dict(frame=frame,confidence=round(lock.confidence,4),
                    referenceWeight=round(lock.reference_weight,4),elapsedMs=round(1000*duration,3),
                    protectedMax=int(dr[protect>10].max()),deltaFromGenerated=float(diff[area].mean()),
                    deltaFromGuide=float(cv.absdiff(result,lock.guide)[area].mean())))
    summary=dict(frames=count,width=w,height=h,fps=fps,
            description="Syntetisk tecknad film. Wan VACE med tecknad referens i ett separat eftersteg.",
            source="exports/demo/original.mp4",generated="reports/coat/plagg.mp4",approved="exports/demo/reference.png",
            columns=["VACE före efterbearbetning","VACE och rörelsekompenserad referens","Förflyttad referens"],
            protectedMax=max(r["protectedMax"] for r in records),
            meanReferenceWeight=float(np.mean([r["referenceWeight"] for r in records])),
            meanConfidence=float(np.mean([r["confidence"] for r in records])),
            totalFilterMs=sum(r["elapsedMs"] for r in records))
    if output:
        (output/"frames.jpg").write_bytes(cv.imencode(".jpg",np.vstack(samples),[cv.IMWRITE_JPEG_QUALITY,94])[1].tobytes())
        (output/"reference.json").write_text(json.dumps({**summary,"records":records},indent=2,ensure_ascii=False),encoding="utf-8")
    return summary


def test_demo():
    stats=actual()
    assert stats["meanConfidence"]>.55
    assert .05<stats["meanReferenceWeight"]<.9


if __name__=="__main__":
    print(json.dumps(actual(HOME/"reports"/"reference"),indent=2,ensure_ascii=False))
