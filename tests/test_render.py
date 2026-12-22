"""Real frame, audio and codec checks on generated, non-private assets."""
import json
import subprocess
import wave
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest

import render

def box(f, layer, x, y, w, h):
    return {"layer": layer, "type":"box", "points":[[x,y],[x+w,y+h]],"radius":.02,"frame":f}


def shot(**kwargs):
    return dict(id="a", sourceIn=0, sourceAssetId="clip", sourceType="video", duration=2, seed=3, **kwargs)


def test_mask():
    s = shot(masks=[box(0,"garment",.1,.2,.3,.5),box(10,"garment",.3,.3,.4,.5),
                    box(0,"protect",.24,.25,.1,.2)], edit={"margin":3,"feather":2})
    masks = render.mask_frame(s,5,100,100)
    assert set(masks) == {"garment","protect","person"}
    assert masks["garment"].dtype == np.uint8 and masks["garment"][42,52] == 255
    assert masks["garment"][42,58] == 0
    assert np.array_equal(masks["protect"],render.mask_frame(s,17,100,100)["protect"])
    g = render.edit_mask(s,5,100,100)
    assert g[40,26]==0 and 0<g[40,18]<255
    assert np.max(g[masks["protect"]>0]) == 0
    s["masks"].append(dict(layer="garment",frame=10,type="erase",points=[[.5,.4]],radius=.05))
    assert render.mask_frame(s,10,100,100)["garment"][40,50] == 0


def test_composition():
    img = np.full((90,160,3),[38,76,151],np.uint8)
    masks = render.mask_frame(shot(masks=[box(0,"garment",.35,.2,.4,.6),
        box(0,"person",.3,.15,.55,.8), box(0,"protect",.45,.3,.14,.4)]),0,160,90)
    for bg in (img // 2, 255 - img):
        for garment in (None, img // 3):
            result = render.compose(img,masks,{"color":"#0000ff","margin":3,"shadow":True,
                "spill":.5,"blur":1,"feather":2,"match":True},bg,garment)
            assert np.all(result[masks["protect"]>0]==img[masks["protect"]>0])
            assert np.all(result[0,0]!=img[0,0])
            assert np.mean(cv.absdiff(result,img)[masks["garment"]>0])>10
            if garment is not None:
                assert np.all(result[40,111]==garment[40,111])
            else:
                assert result[40,111,0]>result[40,111,2]


def test_subtitles():
    captions = [{"start":1.203,"end":64.678,"text":"Å, ä, ö. مرحبا بالعالم"}]
    assert "00:00:01,203 --> 00:01:04,678" in render.subtitles(captions,"srt")
    assert render.subtitles(captions,"vtt").startswith("WEBVTT\n\n00:00:01.203")
    assert "مرحبا" in render.subtitles(captions,"vtt")


def test_reject():
    s = shot()
    with pytest.raises(ValueError):
        render.mask_frame(dict(s,masks=[box(0,"person",float("nan"),.4,.4,.3)]),0,160,90)
    with pytest.raises(ValueError):
        render.run("export",{"project":{"shots":[s],"fps":24},"width":13,"height":-1},{},Path.cwd(),lambda *_:None)


def ff(*args, raw=None):
    return subprocess.run([str(render.FF),"-v","error","-nostdin",*map(str,args)],
                          check=True,input=raw,stdout=subprocess.PIPE,timeout=60).stdout


def source(folder):
    folder.mkdir(exist_ok=True,parents=True)
    clip = folder/"källa.mp4"
    frames = []
    for i in range(50):
        frame = np.full((180,320,3),[95,43,33],np.uint8)
        x = 70+i*2
        cv.rectangle(frame,(x,40),(x+50,150),(30,70,200),-1)
        cv.putText(frame,"ABCDE",(x+1,88),cv.FONT_HERSHEY_SIMPLEX,.45,(200,220,210))
        if i==25:
            frame[:20,:20] = 250
        frames.append(frame)
    audio = folder/"tone.wav"
    with wave.open(str(audio),"wb") as w:
        w.setparams((1,2,48000,0,"NONE",""))
        a = np.zeros(96000,"<i2")
        a[48000:52800] = 16000*np.sin(np.arange(4800)*2*np.pi*440/48000)
        w.writeframes(a.tobytes())
    ff("-y","-f","rawvideo","-pix_fmt","bgr24","-s","320x180","-r","25","-i","pipe:0","-i",audio,
       "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",clip,raw=np.stack(frames).tobytes())
    return {"clip":clip,"tone":audio}


def test_tracking(tmp_path):
    aset = source(tmp_path)
    s = shot(masks=[box(10,"garment",.28,.22,.16,.60)])
    for end in (15,2):
        result = render.run("track",{"shot":s,"fps":25,"from":10,"to":end},aset,tmp_path,lambda *_:None)
        layer = render.mask_frame(dict(s,masks=result["masks"]),end,320,180)["garment"]
        assert abs(np.where(layer>0)[1].mean() - (95+end*2)) < 6


def verify(file,w,h,sec=2,rate=25,check_sync=False):
    data = json.loads(subprocess.check_output([str(render.PROBE),"-v","error","-show_streams","-show_format","-of","json",str(file)]))
    video,audio = data["streams"]
    assert video["width"]==w and video["height"]==h
    assert video["avg_frame_rate"]==f"{rate}/1" and video["pix_fmt"]=="yuv420p"
    assert video["codec_name"]=="h264" and audio["codec_name"]=="aac"
    assert abs(float(data["format"]["duration"])-sec)<=1/rate
    buf = file.read_bytes()
    assert 0<buf.index(b"moov")<buf.index(b"mdat")
    ff("-xerror","-i",file,"-f","null","-")
    frames = np.frombuffer(ff("-i",file,"-f","rawvideo","-pix_fmt","bgr24","-"),np.uint8).reshape((-1,h,w,3))
    assert len(frames)==round(sec*rate)
    assert min(frames.mean((1,2,3)))>3
    if check_sync:
        stream = np.frombuffer(ff("-i",file,"-ac","1","-ar","48000","-f","s16le","-"),"<i2")
        sound = np.where(np.abs(stream)>1000)[0][0]/48000
        video_time = frames[:,:10,:10].mean((1,2,3)).argmax()/rate
        assert abs(video_time-1)<1/rate and abs(sound-video_time)<=1/rate
    return frames


def test_real_export(tmp_path):
    aset=source(tmp_path/"å ä och ö")
    p = {"fps":25,"shots":[shot()],"captions":[{"start":.1,"end":1.7,"text":"Vår vinter. مرحبا"}]}
    params = {"project":p, "width":320,"height":180,"fit":"contain","burn":True}
    out = tmp_path/"resultat"
    out.mkdir()
    r = render.run("export",params,aset,out,lambda *_:None)
    frames=verify(Path(r["file"]),320,180,check_sync=True)
    assert np.max(frames[10,130:,135:])>230
    assert r["metrics"]["encoder"] in ("libx264","h264_nvenc")
    assert list(out.glob("*.srt")) and list(out.glob("*.vtt"))
    r2=render.run("export",params,aset,out,lambda *_:None)
    assert r2["metrics"]["reusedSegments"]>0
    p["audio"]=[{"track":"voice","assetId":"tone","start":0,"sourceIn":0,"volume":.9,"duration":2},
                {"track":"music","assetId":"tone","start":.1,"sourceIn":0,"volume":.3,"duration":1.8,"duck":True}]
    p["shots"][0].update(edit={"speed":.85,"endSpeed":1.15,"mute":True,
        "keyframes":[{"time":0,"x":0,"y":0,"zoom":1},{"time":1,"x":.2,"y":.1,"zoom":1.1}],
        "effect":"grain","strength":.2,"fade":.1})
    r=render.run("export",dict(params,width=180,height=320,fit="cover",encoder="libx264"),aset,out,lambda *_:None)
    verify(Path(r["file"]),180,320)
    assert r["metrics"]["encoder"]=="libx264"



def test_unused_masks_are_not_evaluated(tmp_path):
    from contextlib import ExitStack
    # Rendering an already edited source should keep manual keyframes for later
    # edits without computing signed distance fields during plain playback.
    image = tmp_path / "bakgrund.png"
    pixels = np.full((90,160,3),[48,113,166],np.uint8)
    image.write_bytes(cv.imencode(".png",pixels)[1].tobytes())
    keys = [box(0,"person",.15,.2,.3,.5),box(20,"protect",.2,.25,.3,.2)]
    media = render.Library({"clip":image})
    with ExitStack() as stack:
        scene = render.Scene(stack,shot(masks=keys),media,160,90,25,"contain")
        assert scene.masks is None
        assert np.array_equal(scene.frame(2),pixels)
        other = render.Scene(stack,shot(masks=keys,edit={"brightness":.25}),media,160,90,25,"contain")
        assert other.masks.frames["person"]==[]
        changed = other.frame(2)
        assert np.array_equal(changed[35,45],pixels[35,45])
        assert (changed[0,0]>pixels[0,0]).all()


def test_music_ducking_and_silent_voice(tmp_path):
    from render_audio import mix
    assets = source(tmp_path/"ljud")
    media = render.Library(assets)
    tracks = [{"assetId":"tone","track":track,"start":0,"duration":2,"volume":.6,"duck":True}
              for track in ("voice","music")]
    levels=[]
    for i,(duck,mute) in enumerate(((False,False),(True,False),(True,True))):
        tracks[1]["duck"]=duck
        tracks[0]["mute"]=mute
        path = tmp_path/f"mix-{i}.wav"
        mix(path,media,[],tracks,50,25,lambda _:None)
        with wave.open(str(path),"rb") as wav:
            samples=np.frombuffer(wav.readframes(96000),"<i2").reshape(-1,2)
        levels.append(float(np.abs(samples[51000:52500]).mean()))
    assert levels[2] < levels[1] < .8*levels[0]
