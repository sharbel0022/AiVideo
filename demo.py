"""Build the editable local short Nyckeln till slottet and verify its decoded export."""
import argparse
import datetime
import hashlib
import json
import shutil
import tempfile
import time
import wave
from pathlib import Path

import cv2 as cv
import numpy as np

from demo_art import FPS, H, W
from demo_coat import available as coat_available, button_check
from demo_edit import END, FIRST, SECOND, composite_clip, scenery
from demo_vace import available, digest
from demo_io import HOME, OUT, PROBE, RATE, ffargs, prepare, run, save

TITLE="Nyckeln till slottet"
LINES=("Jag trodde att nyckeln gick till vinden.","Den gick till en annan vinter.")
INPUTS=(
    ("demoOriginal","original.mp4","Hemma med nyckeln"),
    ("demoChange","change.mp4","Förvandlingen · tecknad"),
    ("demoWinter","vista.mp4","Vinterslottet"),
    ("demoAudio","source.wav","Originalljud · nyckeln och klockan"),
    ("demoMusic","music.wav","Musik · genom snön"),
    ("demoReference","reference.png","Blå rock · tecknad referens"),
    ("demoHall","hall.png","Slottssalen"),
    ("demoCastle","castle.png","Vinterlandskap · tecknat"),
)
OUTPUTS=(
    ("demoCompare","comparison.mp4","Jämförelse"),
    ("demoMovie","movie.mp4",TITLE),
)


def store(filename:str,doc):
    target=OUT/filename
    temp=target.with_suffix(".writing.json")
    temp.write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    temp.replace(target)


def asset_table(voice:bool,final:bool=False,flux:bool=False):
    items=list(INPUTS)
    if voice:
        items.append(("demoVoice","voice.wav","Berättarröst · svenska"))
    if flux:
        items.append(("demoAIReference","coat-ai.png","Rock med silverknappar · FLUX.2"))
        items[1]=("demoChange","change.mp4","Förvandlingen · rörelseföljd AI-referens")
    if final:
        items.extend(OUTPUTS)
    kinds={".wav":"audio",".mp4":"video",".png":"image"}
    manifest=[]
    for aid,filename,caption in items:
        path=OUT/filename
        if not path.is_file() or path.is_symlink() or path.resolve().parent!=OUT.resolve():
            raise ValueError(f"En demonstrationsfil saknas eller är ogiltig. Se {filename}.")
        manifest.append(dict(id=aid,file=filename,name=caption,kind=kinds[path.suffix]))
    return manifest


def narration():
    path=OUT/"voice.wav"
    error=None
    if not path.is_file():
        try:
            from voices import speech
            pending=path.with_suffix(".writing.wav")
            speech(" ".join(LINES),pending)
            pending.replace(path)
        except (ImportError,RuntimeError,OSError,ValueError,StopIteration) as exc:
            error=f"Svensk röst saknas ({type(exc).__name__})."
    layer=[]
    if path.is_file():
        with wave.open(str(path),"rb") as wav:
            samples=wav.readframes(wav.getnframes())
            rate=wav.getframerate()
            if wav.getnchannels()!=1 or wav.getsampwidth()!=2:
                raise ValueError("Demorösten måste vara 16 bitar mono.")
            duration=wav.getnframes()/rate
        if not 2.4<duration<7.9:
            raise ValueError("Kontrollera längden på berättarrösten.")
        # Locate a quiet interval between the two known sentences.
        signal=np.frombuffer(samples,dtype="<i2").astype(np.float32)/32768.
        energy=cv.blur((signal*signal).reshape(1,-1),(int(.111*rate),1)).ravel()
        lo,hi=int(len(signal)*.42),int(len(signal)*.62)
        cut=(lo+int(np.argmin(energy[lo:hi])))/rate
        for start,offset,length in [(.94,0,cut),(7.13,cut,duration-cut)]:
            layer.append(dict(assetId="demoVoice",track="voice",start=start,sourceIn=round(offset,6),
                              duration=round(length,6),volume=.79,fade=.016))
    return layer,error


def project(masks:list,voice:list,winter:dict,vace=None,flux=False) -> dict:
    from server_validation import project_data
    exterior="genererad" if winter["file"].endswith(".mp4") else "tecknad"
    wardrobe="AI-genererad blå tröja följd av tecknad rock" if vace else "tecknat plaggbyte"
    if flux:
        wardrobe=("Wan VACE och " if vace else "")+"en rörelseföljd rock från FLUX.2"
    shots=[]
    for i,(asset,seconds,action,clothing,place,lens,light,prompt) in enumerate([
        ("demoOriginal",FIRST,"Elias får syn på en nyckel och plockar upp den.","Roströd tröja",
         "Vardagsrummet","Halvbild","Solnedgång","A bearded man in a rust sweater finds a golden key at sunset."),
        ("demoChange",SECOND-FIRST,"Han höjer nyckeln. En slottssal tar form omkring honom.",
         "Marinblå rock med silverknappar","Slottssalen","Halvbild","Månljus och stearinljus",
         "Double-breasted navy wool coat with silver buttons. Keep the man's face, hand and golden key intact."),
        ("demoWinter",END-SECOND,"På andra sidan väntar ett snötäckt slott.","","Vinterslottet",
         "Vidbild","Blå timmen","Nordic castle in the snowy mountains, blue hour, warm glowing windows.")]):
        shots.append(dict(id=f"nyckeln{i+1}",duration=seconds,sourceType="video",sourceAssetId=asset,sourceIn=0,
                          action=action,dialogue="",narration=[LINES[0],"",LINES[1]][i],wardrobe=clothing,
                          background=place,camera=lens,lighting=light,prompt=prompt,referenceIds=["demoAIReference" if flux else "demoReference"] if i==1 else [],
                          seed=1302+i,masks=masks[i] if i<2 else [],edit={"mute":True}))
    captions=[dict(start=.88,end=3.63,text=LINES[0]),dict(start=7.06,end=9.91,text=LINES[1])]
    if voice:
        for index,row in enumerate(voice):
            captions[index]["end"]=max(captions[index]["end"],round(row["start"]+row["duration"]+.18,3))
    audio=[dict(assetId="demoAudio",track="music",start=0,sourceIn=0,duration=SECOND,volume=1),
           dict(assetId="demoMusic",track="music",start=0,sourceIn=0,duration=END,volume=1,duck=True),*voice]
    return project_data(dict(version=1,projectId="nyckeln-till-slottet",title=TITLE,language="sv",aspectRatio="16:9",
                    fps=FPS,characters=["Elias"],locations=[x["background"] for x in shots],style="Illustration",shots=shots,
                    summary=f"Ett rum i skymning, en nyckel och en annan vinter. Syntetiskt prov med {wardrobe} och {exterior} slutscen.",
                    audio=audio,captions=captions))


def probe(name:str):
    meta=json.loads(run([str(PROBE),"-v","error","-show_streams","-of","json",str(OUT/name)]))
    run(ffargs()+["-xerror","-i",str(OUT/name),"-f","null","-"])
    return meta["streams"]


def media_check(name,seconds,width=W,height=H,audio=True):
    streams=probe(name)
    video=next(x for x in streams if x["codec_type"]=="video")
    sound=next((x for x in streams if x["codec_type"]=="audio"),None)
    assert video["codec_name"]=="h264" and video["pix_fmt"]=="yuv420p"
    assert (video["width"],video["height"])==(width,height)
    assert video["avg_frame_rate"]=="24/1" and int(video["nb_frames"])==round(seconds*FPS)
    assert abs(float(video["duration"])-seconds)<1/FPS
    if audio:
        assert sound and sound["codec_name"]=="aac" and abs(float(sound["duration"])-seconds)<=1/FPS
    path=OUT/name
    with path.open("rb") as f:
        header=f.read(4096)
    assert header.find(b"moov")>=0 and (header.find(b"mdat")<0 or header.find(b"moov")<header.find(b"mdat"))
    return dict(name=name,video=video["codec_name"],format=video["pix_fmt"],audio=sound and sound["codec_name"],
                frames=video["nb_frames"],width=width,height=height,fps=video["avg_frame_rate"],duration=float(video["duration"]),
                size=path.stat().st_size,faststart=True,fullDecode=True)


def mono(name):
    samples=run(ffargs()+["-i",str(OUT/name),"-vn","-ac","1","-ar",str(RATE),"-f","f32le","pipe:1"])
    return np.frombuffer(samples,dtype="<f4")


def sync(voice):
    """Align the soundtrack against its dry stems and frames against decoded inputs."""
    audio=mono("movie.mp4")
    checks=[]
    starts=[("music.wav",4.2,0),("source.wav",1.397,0)]
    if voice:
        starts.extend(("voice.wav",entry["start"]+.11,entry["sourceIn"]-entry["start"]) for entry in voice)
    for name,start,offset in starts:
        s=round(start*RATE)
        index=round((start+offset)*RATE)
        ref=mono(name)[index:index+RATE//2]
        window=audio[s-RATE//4:s+len(ref)+RATE//4]
        confidence=cv.matchTemplate(window[None,:],ref[None,:],cv.TM_CCORR_NORMED).ravel()
        best=int(np.argmax(confidence))
        checks.append(dict(file=name,start=start,seconds=round((best-RATE//4)/RATE,6),
                           correlation=round(float(confidence[best]),4)))
    candidates=[c for c in checks if c["correlation"]>.55]
    if not candidates or any(abs(c["seconds"])>1/FPS for c in candidates):
        raise AssertionError(f"AV-kontroll misslyckades. {checks}")
    cv.setNumThreads(3)
    selected={3,47,70,72,93,114,120,143,145,185,191,192,200,248,265,287}
    video=cv.VideoCapture(str(OUT/"movie.mp4"))
    frames=[]
    errors=[]
    lumas=[]
    timeline=(("original.mp4",FIRST),("change.mp4",SECOND-FIRST),("vista.mp4",END-SECOND))
    index=0
    try:
        for filename,seconds in timeline:
            original=cv.VideoCapture(str(OUT/filename))
            try:
                for _ in range(seconds*FPS):
                    ok,frame=video.read()
                    baseline,src=original.read()
                    assert ok and baseline
                    small=cv.resize(frame,(448,252),interpolation=cv.INTER_AREA)
                    lumas.append(float(cv.cvtColor(small,cv.COLOR_BGR2GRAY).mean()))
                    # Ignore only subtitle area for frame alignment after H.264 compression.
                    if index in selected:
                        frames.append(small[:,:,::-1])
                        def sample(img):
                            return cv.resize(cv.cvtColor(img[:541],cv.COLOR_BGR2GRAY),(320,144),interpolation=cv.INTER_AREA)
                        mae=float(cv.absdiff(sample(frame),sample(src)).mean())
                        errors.append(dict(index=index,mae=round(mae,3)))
                    index+=1
            finally:
                original.release()
    finally:
        video.release()
    if min(lumas)<12 or max(lumas)>242 or max(e["mae"] for e in errors)>8:
        raise AssertionError(f"Bildkontroll misslyckades. {errors}")
    save("contact.jpg",np.vstack([np.hstack(frames[i:i+4]) for i in range(0,len(frames),4)]))
    return dict(audio=checks,video=errors,luma=[round(min(lumas),2),round(max(lumas),2)],
                peak=round(float(np.max(np.abs(audio))),4))


def make_movie(masks,winter,vace=None,flux=False):
    import render
    layers,reason=narration()
    p=project(masks,layers,winter,vace,flux)
    table=asset_table(bool(layers),flux=flux)
    resources={entry["id"]:OUT/entry["file"] for entry in table}
    params=dict(project=p,width=W,height=H,fit="contain",burn=True)
    (HOME/"cache").mkdir(exist_ok=True,parents=True)
    percentages=[]
    def feedback(fraction,message):
        tenth=int(10*fraction)
        if tenth not in percentages:
            print(f"{tenth*10:3d}% {message}",flush=True)
            percentages.append(tenth)
    with tempfile.TemporaryDirectory(prefix="demo-",dir=HOME/"cache") as path:
        result=render.run("export",params,resources,Path(path),feedback)
        for extension in (".mp4",".srt",".vtt"):
            result["file"].with_suffix(extension).replace(OUT/("movie"+extension))
    manifest=asset_table(bool(layers),True,flux)
    if vace:
        manifest.extend([dict(id="demoVace",file="vace.mp4",name="Wan VACE · plaggprov",kind="video"),
                         dict(id="demoVaceCompare",file="vace-compare.mp4",name="Wan VACE · jämförelse",kind="video")])
    p["_assets"]=manifest
    store("project.json",p)
    return dict(export=result["metrics"],narration=layers,voiceError=reason)


def verify(voice):
    clips=[media_check("original.mp4",8),media_check("comparison.mp4",8,height=436),
           media_check("backgrounds.mp4",73/FPS,height=360,audio=False),
           media_check("change.mp4",5,audio=False),media_check("vista.mp4",4,audio=False),
           media_check("movie.mp4",12)]
    return dict(clips=clips,sync=sync(voice))


def main():
    parser=argparse.ArgumentParser(description="Bygg Nyckeln till slottet lokalt")
    parser.add_argument("--source",action="store_true",help="Skapa bara källklipp och masker")
    parser.add_argument("--reuse",action="store_true",help="Återanvänd oförändrade tecknade scener")
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if OUT.is_symlink() or not OUT.resolve().is_relative_to(HOME):
        raise ValueError("Demomappen ska finnas under Filmverkstans datamapp.")
    if shutil.disk_usage(OUT).free<16*1024**3:
        raise ValueError("Demoprojektet behöver 1 GiB arbetsutrymme utöver 15 GiB reserv.")
    cv.setNumThreads(2)
    start=time.perf_counter()
    if args.source or not args.reuse or not all((OUT/f).is_file() for f in ("original.mp4","mask.mp4","person.mp4","protect.mp4","reference.png","source.wav")):
        prepare()
    if args.source:
        return
    vace=available()
    flux=coat_available()
    # Only the first two scenes may be reused. The vista is always regenerated.
    edit_source=Path(__file__).with_name("demo_edit.py").read_text(encoding="utf-8").split("def horizon_plate(")[0]
    fingerprint=[digest(Path(__file__).with_name(f)) for f in ("demo_art.py","demo_io.py","render_masks.py","render_reference.py","demo_coat.py")]
    fingerprint.append(hashlib.sha256(edit_source.encode("utf-8")).hexdigest())
    fingerprint.append(vace["rawSha256"] if vace else None)
    fingerprint.append(digest(OUT/"coat-ai.png") if flux else None)
    cache={}
    if args.reuse and all((OUT/f).exists() for f in ("layers.json","change.mp4","comparison.mp4","backgrounds.mp4","music.wav")):
        cache=json.loads((OUT/"layers.json").read_text(encoding="utf-8"))
    reuse=cache.get("fingerprint")==fingerprint
    if reuse:
        metrics,masks=cache["metrics"],cache["masks"]
    else:
        metrics,masks=composite_clip(vace,flux)
        store("layers.json",dict(metrics=metrics,masks=masks,fingerprint=fingerprint))
    winter=scenery()
    result=make_movie(masks,winter,vace,flux)
    checks=verify(result["narration"])
    data=dict(time=datetime.datetime.now().astimezone().isoformat(),elapsedSeconds=round(time.perf_counter()-start,3),
              reusedAnimation=reuse,source="Syntetisk tecknad testfilm",coat="VACE i ruta 108–124 ger en blå tröja. Rockslag och knappar är tecknade." if vace else "Tecknad referens, ej generativt klädbyte",
              scene3=winter,composite=metrics,**result,**checks)
    if flux:
        store("coat-motion.json",button_check())
        data["coat"]=("VACE i ruta 108–124 ger en blå tröja. " if vace else "")+"FLUX.2 skapade rocken på en stillbild som rörelsekompenseras i ruta 120–191."
    store("verify.json",data)
    print(f"Demofilm sparad i {OUT/'movie.mp4'}",flush=True)


if __name__=="__main__":
    main()
