"""Reproducible, entirely local acceptance clips. Run directly to retain evidence."""
from __future__ import annotations

import json
import os
import subprocess as sp
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

import cv2 as cv
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import render
import render_media as rm
from render_masks import finish
from server_queue import Meter
from test_render import box, ff, shot, source, verify


def _video_info(file:Path):
    return json.loads(sp.check_output([str(render.PROBE),"-v","error","-show_streams","-show_format",
                  "-of","json",str(file)]))["streams"]


def _monitor(kind,params,assets,out):
    meter = Meter(os.getpid())
    def observe(frac,msg):
        meter.sample()
    meter.sample()
    try:
        job = render.run(kind,params,assets,out,observe)
        meter.sample()
        return job["metrics"] | meter.summary(),Path(job["file"])
    finally:
        meter.close()


def marker_run(root:Path):
    aset = source(root/"källa")
    project = dict(fps=25,shots=[shot()],
        captions=[{"start":.1,"end":1.9,"text":"Årets första snö.\nالمفتاح إلى القصر"}])
    params = dict(project=project,width=1280,height=720,fit="contain",burn=True)
    stats,file = _monitor("export",params,aset,root/"liggande")
    verify_data = _video_info(file)
    audio = np.frombuffer(ff("-i",file,"-map","0:a:0","-ar",48000,"-ac",1,"-f","s16le","-"),"<i2")
    frames = np.frombuffer(ff("-i",file,"-vf","scale=320:180","-pix_fmt","gray","-f","rawvideo","-"),
                           np.uint8).reshape((-1,180,320))
    light_time = float(np.argmax(frames[:,:15,:15].mean((1,2))))/25
    sound_time = float(np.where(np.abs(audio)>1000)[0][0])/48000
    assert light_time==1 and abs(light_time-sound_time)<=1/25
    assert len(frames)==50 and min(frames.mean((1,2)))>15
    ff("-y","-ss",.7,"-i",file,"-frames:v",1,root/"sv-ar.png")
    ff("-xerror","-i",file,"-f","null","-")
    video,track=verify_data
    assert video["codec_name"]=="h264" and track["codec_name"]=="aac" and video["pix_fmt"]=="yuv420p"
    stats.update(lightSeconds=light_time,pulseSeconds=sound_time,
         deltaFrames=abs(light_time-sound_time)*25,minMeanLuma=float(min(frames.mean((1,2)))),
         videoCodec=video["codec_name"],audioCodec=track["codec_name"],pixelFormat=video["pix_fmt"],
         fullDecode=True,faststart=file.read_bytes().index(b"moov")<file.read_bytes().index(b"mdat"))
    return stats


def mobile_run(root:Path):
    assets = source(root/"mobil")
    mobile = root/"mobil"/"mobil.mov"
    warped = root/"mobil"/"vfr.mp4"
    ff("-y","-i",assets["clip"],"-an","-vf","select='if(lt(n,20),not(mod(n,2)),1)'",
       "-fps_mode","vfr","-c:v","libx264",warped)
    ff("-y","-display_rotation","90","-i",warped,"-c:v","copy","-an",mobile)
    media = rm.Library({"m":mobile}).get("m")
    assert media.info["vfr"] and not media.info["audio"] and media.info["rotation"] in (90,270)
    assert (media.info["width"],media.info["height"])==(180,320)
    s = dict(shot(),duration=2.2,sourceAssetId="m")
    p = {"fps":30,"shots":[s]}
    stats,file = _monitor("export",dict(project=p,width=720,height=1280,fit="contain",burn=False),
                          {"m":mobile},root/"stående")
    ff("-xerror","-i",file,"-f","null","-")
    raw = ff("-i",file,"-vf","scale=180:320","-pix_fmt","bgr24","-f","rawvideo","-")
    frames = np.frombuffer(raw,np.uint8).reshape((-1,320,180,3))
    assert len(frames)==66 and min(frames.mean((1,2,3)))>10
    y_positions = [float(np.where(frame[:,:,2]>150)[0].mean()) for frame in frames]
    assert abs(y_positions[0]-y_positions[-1])>75
    silence = np.frombuffer(ff("-i",file,"-map","0:a:0","-f","s16le","-"),"<i2")
    assert len(silence)>0 and np.abs(silence).max()==0
    stats.update(rotation=media.info["rotation"],vfr=media.info["vfr"],silent=True,
                 fullDecode=True,startY=y_positions[0],endY=y_positions[-1])
    return stats


def combined(root:Path):
    assets = source(root/"kombination")
    other = root/"kombination"/"andra.png"
    other.write_bytes(cv.imencode(".png",np.full((180,320,3),[153,120,54],np.uint8))[1].tobytes())
    assets["bg"] = other
    # Foreground covers moving rectangle, with a protected "hand" island moving across its middle.
    layers = []
    for frame in (0,49):
        x = (70+frame*2)/320
        layers += [box(frame,"person",x,.216,.16,.63),box(frame,"garment",x,.42,.16,.4),
                   box(frame,"protect",x+frame*.002,.44,.05,.13)]
    a = shot(masks=layers,edit=dict(backgroundId="bg",color="#112bc2",margin=1,feather=1,transition=.24))
    b = dict(shot(),sourceType="image",sourceAssetId="bg",id="b",duration=.75,camera="zoom")
    c = dict(a,id="c",duration=2.17,edit=dict(backgroundId="clip",loop="reverse",color="#404080",margin=3,
                                               match=True,feather=1,blur=4,spill=.3,shadow=True))
    project = {"fps":24,"shots":[a,b,c],"captions":[{"start":1.4,"end":3.4,"text":"En vinter."}]}
    params = dict(project=project,width=384,height=384,fit="cover",burn=True)
    stats,file = _monitor("export",params,assets,root/"kvadrat")
    frames = verify(file,384,384,sec=118/24,rate=24)
    assert stats["maxProtectedDifference"]==0 and stats["protectedPixels"]>1000 and stats["changedPixels"]>100000
    assert stats["segments"]==4
    for i in [0,20,47,48,66,100,113,114,117]:
        assert frames[i].std()>5
    joined = np.vstack([np.hstack(frames[i]) for i in [[0,20,47],[48,66,100],[113,114,117]]])
    (root/"segment.png").write_bytes(cv.imencode(".png",joined)[1].tobytes())
    stats.update(fullDecode=True,segmentSamples=[0,20,47,48,66,100,113,114,117])
    return stats


def test_effects():
    frame = np.array(np.random.default_rng(42).integers(10,250,(100,160,3)),np.uint8)
    protected = np.zeros((100,160),np.uint8)
    protected[30:57,67:99]=255
    for effect in ["grain","rain","vignette","mist"]:
        s = shot(edit={"effect":effect,"strength":.73})
        changed = finish(frame,s,.65,16,protected)
        assert np.array_equal(changed[protected>0],frame[protected>0])
        assert cv.absdiff(changed,frame).sum()>100
        assert np.array_equal(changed,finish(frame,s,.65,16,protected))
    for camera in ["shake","zoom","pan","tilt"]:
        changed = finish(frame,shot(camera=camera),.65,16)
        assert not np.array_equal(changed,frame)


def test_combined(tmp_path):
    combined(tmp_path)


def test_rotated_vfr(tmp_path):
    mobile_run(tmp_path)


def test_still_only_preview(tmp_path):
    photo = tmp_path/"bild.png"
    photo.write_bytes(cv.imencode(".png",np.full((100,200,3),90,np.uint8))[1].tobytes())
    p = {"fps":24,"shots":[dict(shot(),sourceType="image")]}
    stats,file = _monitor("preview",dict(project=p,width=160,height=80,fit="stretch",burn=False,seconds=1/24),
                          {"clip":photo},tmp_path/"en")
    assert stats["frames"]==1
    verify(file,160,80,sec=1/24,rate=24)


def test_checkpoint(tmp_path,monkeypatch):
    # Stop in frame 55 after a complete two-second segment, then resume.
    monkeypatch.setattr(render,"HOME",tmp_path)
    assets = source(tmp_path/"kontroll")
    p = {"fps":25,"shots":[dict(shot(),duration=2.4)]}
    params = dict(project=p,width=160,height=90,fit="cover",burn=False)
    def cancel(frac,msg):
        if .79<frac<.9:
            raise InterruptedError("Avbrutet test")
    with pytest.raises(InterruptedError):
        render.run("export",params,assets,tmp_path/"avbrott",cancel)
    cached = list((tmp_path/"cache"/"segments").glob("*.mp4"))
    assert len(cached)==1
    stats,file = _monitor("export",params,assets,tmp_path/"omstart")
    assert stats["reusedSegments"]==1
    verify(file,160,90,sec=2.4)
    cached[0].write_bytes(b"skadat"*300)
    again,file = _monitor("export",params,assets,tmp_path/"reparation")
    assert again["reusedSegments"]==1
    verify(file,160,90,sec=2.4)


if __name__=="__main__":
    root = rm.HOME/"reports"/"render"
    root.mkdir(exist_ok=True,parents=True)
    evidence = {"time":datetime.now(timezone.utc).isoformat(),
                "source":"Egen syntetisk testsekvens med flyttad rektangel, ljudpuls och ljusmarkör",
                "nvencProbe":render.nvenc_ok(),"landscape":marker_run(root),
                "portrait":mobile_run(root),"mixed":combined(root)}
    text = json.dumps(evidence,ensure_ascii=False,indent=2)
    (root/"render.json").write_text(text,encoding="utf-8")
    print(text)
