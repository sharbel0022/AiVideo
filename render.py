"""Filmverkstan's local editing worker.

Public API: run(kind, params, assets, out, progress), mask_frame and edit_mask.
Projects provide IDs only. The queue supplies resolved immutable asset paths.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess as sp
import time
import uuid
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

import cv2 as cv
import numpy as np

from render_audio import mix, subtitles
from render_masks import (GUARDS, Masks, camera, compose, edit_mask, finish, mask_frame, number,
                          protection, valid_size)
from render_layers import BackgroundMotion, GarmentGuides, Overlays, linked_layers
from render_media import FF, PROBE, HOME, FLAGS, Library, Ramp, Reader, launch, pipe, resize
from render_track import track
from render_quality import LockedLuma, QualitySummary, retain_best

__all__ = ["run","mask_frame","edit_mask","compose","subtitles","FF","PROBE","nvenc_ok"]
Progress = Callable[[float,str],None]
NVENC = "h264_nvenc"
SOFTWARE = "libx264"
LOCKED_LUMA_LIMIT = 3.


def nvenc_ok() -> bool:
    try:
        launch(["-f","lavfi","-i","testsrc2=s=320x180:r=24","-frames:v",3,
                "-c:v",NVENC,"-pix_fmt","yuv420p","-f","null","-"],timeout=20)
        return True
    except (RuntimeError,sp.TimeoutExpired):
        return False


def _fingerprint(data) -> str:
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False,
                         separators=(",",":")).encode()).hexdigest()


def _timeline(project,seconds):
    shots,fps = project["shots"],project["fps"]
    if not shots or fps not in (24,25,30):
        raise ValueError("Välj minst en tagning och 24, 25 eller 30 bilder per sekund.")
    limit = max(1,round(number(seconds,1e-6,14400,"filmlängd")*fps))
    time = 0.
    cursor = 0
    for shot in shots:
        time += number(shot["duration"],1e-6,14400,"klipplängd")
        end = min(limit,round(time*fps))
        if end<=cursor:
            raise ValueError("Varje tagning behöver minst en hel bildruta.")
        yield shot,cursor,end-cursor
        cursor = end
        if end>=limit:
            break


def _cues(captions,start,end):
    return [{"text":c["text"],"start":max(0,c["start"]-start),"end":min(end,c["end"])-start}
            for c in captions if c["start"]<end and c["end"]>start]


def _active_masks(shot:dict) -> list:
    """Keep inactive keyframes in the project without decoding them for playback."""
    opts = shot.get("edit") or {}
    layers = set()
    if opts.get("backgroundId"):
        layers.update(("person","background",*GUARDS))
    if opts.get("garmentId") or opts.get("color") or opts.get("garmentGuides"):
        layers.update(("garment",*GUARDS))
    if (opts.get("identityLock") or opts.get("overlays") or (opts.get("effect") and opts.get("strength",.4)) or opts.get("brightness",0)
            or opts.get("contrast",1)!=1 or opts.get("saturation",1)!=1):
        layers.update(GUARDS)
    if not layers:
        return []
    return [s for s in shot.get("masks",[]) if s["layer"] in layers]


def _signature(shot:dict,library:Library) -> str:
    edit = {k:v for k,v in (shot.get("edit") or {}).items() if k not in ("volume","mute")}
    ids = [shot.get("sourceAssetId"),edit.get("backgroundId"),edit.get("garmentId"),*linked_layers(shot)]
    digests = [library.get(i).digest if i else None for i in ids]
    return _fingerprint([digests,edit,_active_masks(shot),shot.get("camera"),
                         shot.get("seed"),shot.get("sourceIn"),shot.get("duration")])


class Scene:
    """Readers are opened lazily, so a cache hit performs no frame decoding."""
    def __init__(self,stack:ExitStack,shot:dict,library:Library,w:int,h:int,fps:int,fit:str):
        self.shot,self.edit = shot,shot.get("edit") or {}
        self.w,self.h,self.fps,self.fit = w,h,fps,fit
        self.ramp = Ramp.from_shot(shot)
        self.offset = number(shot.get("sourceIn",0),0,14400,"inpunkt")
        src = library.get(shot.get("sourceAssetId")).visual()
        if src.info["kind"]=="video" and self.offset>=src.info["duration"]:
            raise ValueError("Inpunkten ligger efter filmens slut.")
        self.dims = src.scaled(w,h,fit)
        self.source = stack.enter_context(Reader(src,self.dims,fps))
        self.bg = None
        self.fabric = None
        active = _active_masks(shot)
        self.masks = Masks({"masks":active},*self.dims) if active else None
        if self.edit.get("backgroundId"):
            bg = library.get(self.edit["backgroundId"]).visual()
            self.bg = stack.enter_context(Reader(bg,bg.scaled(*self.dims,"cover"),fps,self.edit.get("loop","loop")))
        if self.edit.get("garmentId"):
            fabric = library.get(self.edit["garmentId"]).visual()
            self.fabric = stack.enter_context(Reader(fabric,self.dims,fps))
        linked_layers(shot)
        self.locked = self.edit.get("identityLock",False)
        if self.locked and not any(m["layer"] in GUARDS for m in active):
            raise ValueError("IDENTITY LOCK kräver en mask för ansikte, hår, händer, hud, förgrund eller skydd.")
        self.overlays = Overlays(stack,self.edit.get("overlays",[]),library,self.dims,fps)
        self.guides = None
        if self.edit.get("garmentGuides") and self.masks:
            anchors = stack.enter_context(Reader(src,self.dims,fps))
            self.guides = GarmentGuides(shot,library,self.dims,fps,self.masks,
                                       lambda i: anchors.at(self._source_index(i)))
        self.composite = bool(self.bg or self.fabric or self.edit.get("color") or self.edit.get("garmentGuides"))
        if self.composite and not self.masks:
            raise ValueError("Lägg till en mask innan du byter miljö eller plagg.")
        self.motion = None
        if self.bg and self.edit.get("followCamera"):
            self.motion = BackgroundMotion(self.source.at(self._source_index(0)),self._exclude(self.masks.at(0)))
        self.strict_max = 0
        self.changed = 0
        self.protected = 0

    @staticmethod
    def _exclude(mats):
        subject = cv.bitwise_or(mats["person"],protection(mats))
        if "background" in mats:
            subject = cv.bitwise_or(subject,cv.bitwise_not(mats["background"]))
        return subject

    def _source_index(self,index:int) -> int:
        return round((self.offset+self.ramp.source(index/self.fps))*self.fps)

    def frame(self,index:int):
        seconds = index/self.fps
        original = self.source.at(self._source_index(index))
        image = original
        protected = None
        self.guard = None
        if self.masks:
            mats = self.masks.at(index)
            protected = protection(mats)
            if self.composite:
                bg = resize(self.bg.at(index),*self.dims,"cover") if self.bg else None
                if self.motion:
                    bg = self.motion.apply(original,self._exclude(mats),bg)
                garment = self.fabric.at(index) if self.fabric else None
                if self.guides:
                    garment = self.guides.fabric(index,original,mats,garment)
                image = compose(original,mats,self.edit,bg,garment)
            if self.overlays.layers:
                image = self.overlays.apply(image,index)
                cv.copyTo(original,protected,image)
            diff = cv.absdiff(image,original)
            self.changed += cv.countNonZero(cv.cvtColor(diff,cv.COLOR_BGR2GRAY))
            if self.locked:
                mask = resize(camera(protected,self.shot,seconds),self.w,self.h,self.fit)
                if not cv.countNonZero(mask):
                    raise ValueError(f"IDENTITY LOCK saknar synligt skydd i bildruta {index}. Kontrollera mask och utsnitt.")
                self.guard = (resize(camera(original,self.shot,seconds),self.w,self.h,self.fit),mask)
            else:
                self.protected += cv.countNonZero(protected)
                self.strict_max = max(self.strict_max,int(cv.norm(image,original,cv.NORM_INF,protected)))
        else:
            image = self.overlays.apply(image,index)
        image = finish(image,self.shot,seconds,index,protected)
        return resize(image,self.w,self.h,self.fit)

    def restore(self,frame:np.ndarray) -> np.ndarray:
        """Last write before the raw BGR encoder pipe, after all timed effects."""
        raw,mask = self.guard
        result = frame.copy()
        cv.copyTo(raw,mask,result)
        difference = int(cv.norm(raw,result,cv.NORM_INF,mask))
        if difference:
            raise ValueError("IDENTITY LOCK kunde inte återställa alla skyddade pixlar.")
        self.protected += cv.countNonZero(mask)
        return result


def _caption_source(work:Path,w:int,h:int,fps:int,count:int):
    # Render libass on a transparent surface so the last pixel write still
    # belongs to IDENTITY LOCK. BGRA from libass is premultiplied here.
    layer = f"color=black@0:s={w}x{h}:r={fps},format=bgra,ass=filename=captions.ass:alpha=1:shaping=complex"
    return pipe(["-f","lavfi","-i",layer,"-frames:v",count,"-pix_fmt","bgra","-f","rawvideo","pipe:1"],cwd=work)


def _caption_frame(stream,frame):
    h,w = frame.shape[:2]
    raw = stream.read(w*h*4)
    if len(raw)!=w*h*4:
        raise ValueError("Undertextlagret är ofullständigt.")
    overlay = np.frombuffer(raw,np.uint8).reshape((h,w,4))
    alpha = overlay[:,:,3].astype(np.float32)/255
    return cv.add(overlay[:,:,:3],cv.multiply(frame,cv.cvtColor(1-alpha,cv.COLOR_GRAY2BGR),dtype=cv.CV_8U))


def _encode(scene,begin,end,full_length,successor,transition,work,target,codec,cues,onframe,quantizer=17):
    w,h,fps = scene.w,scene.h,scene.fps
    args = ["-f","rawvideo","-pix_fmt","bgr24","-s",f"{w}x{h}","-framerate",fps,"-i","pipe:0","-an"]
    filters = ["scale=out_color_matrix=bt709","format=yuv420p"]
    if cues:
        (work/"captions.ass").write_text(subtitles(cues,"ass",w,h),encoding="utf-8")
        if not scene.locked:
            filters.append("ass=filename=captions.ass:shaping=complex")
    args.extend(["-vf",",".join(filters),"-c:v",codec,"-g",fps*2,"-bf","0","-pix_fmt","yuv420p",
                 "-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709",
                 "-video_track_timescale","90000"])
    if codec==NVENC:
        args += ["-preset","p4","-rc","vbr","-cq",quantizer,"-b:v","0"]
    else:
        args += ["-preset","veryfast","-crf",quantizer,"-threads","6"]
    args.append(target)
    luma = LockedLuma(w,h) if scene.locked else None
    fade = min(round(number(scene.edit.get("fade",0),0,14400,"toning")*fps),full_length//2)
    with ExitStack() as stack:
        output = stack.enter_context(pipe(args,writing=True,cwd=work))
        text = stack.enter_context(_caption_source(work,w,h,fps,end-begin)) if cues and scene.locked else None
        for index in range(begin,end):
            frame = scene.frame(index)
            if fade:
                k = min(1,(index+1)/fade,(full_length-index)/fade)
                if k<1:
                    frame = cv.convertScaleAbs(frame,alpha=k)
            if successor is not None and index>=full_length-transition:
                weight = (1+index-full_length+transition)/(1+transition)
                frame = cv.addWeighted(frame,1-weight,successor,weight,0)
            if text is not None:
                frame = _caption_frame(text,frame)
            if scene.locked:
                frame = scene.restore(frame)
                luma.observe(frame,scene.guard[1])
            output.write(np.ascontiguousarray(frame).data)
            if index%5==0 or index==end-1:
                onframe(index+1)
    return luma.scores(target) if luma else []


def _reserve(directory:Path,extra=0):
    if shutil.disk_usage(directory).free < 15*1024**3+extra:
        raise ValueError("För lite ledigt utrymme för exporten. Minst 15 GiB måste finnas kvar.")


def _digest(path:Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def _cached(path:Path) -> dict|None:
    marker = path.with_suffix(".json")
    if path.is_symlink() or marker.is_symlink():
        raise ValueError("Oväntad länk i projektets mellanlagring.")
    if not (path.is_file() and marker.is_file()) or marker.stat().st_size>1000:
        return None
    try:
        stored = json.loads(marker.read_text(encoding="ascii"))
        if (isinstance(stored,dict) and stored.get("sha256")==_digest(path)
                and all(type(stored.get(k)) is int for k in ("changed","protected","delta"))):
            return stored
    except (OSError,ValueError):
        # A partial marker is never a successful checkpoint. Recreate this segment.
        return None
    return None


def _segments(timeline,library,dims,fps,fit,captions,work,cache,encoder,progress):
    total = sum(row[2] for row in timeline)
    files = []
    quality = QualitySummary()
    reused,changed,protected,max_delta = 0,0,0,0
    version = _fingerprint([hashlib.sha256(f.read_bytes()).hexdigest()
                            for f in sorted(Path(__file__).parent.glob("render*.py"))]+[FF.stat().st_mtime_ns])
    signatures = [_signature(item[0],library) for item in timeline]
    for i,(shot,offset,count) in enumerate(timeline):
        def step(local):
            position = offset+local
            progress(.04+.83*position/total,f"Bild {position} av {total} • {encoder}")
        length = max(count,round(shot["duration"]*fps))
        transition = min(length,round(number((shot.get("edit") or {}).get("transition",0),0,14400)*fps))
        successor = None
        with ExitStack() as stack:
            scene = None
            for begin in range(0,count,2*fps):
                end = min(count,begin+2*fps)
                cues = _cues(captions,(offset+begin)/fps,(offset+end)/fps)
                blend = i+1<len(timeline) and transition and end>length-transition
                key = _fingerprint([version,signatures[i],signatures[i+1] if blend else None,
                                    begin,end,length,dims,fps,fit,encoder,cues])
                # Base32 keeps every digest bit, even on case-insensitive Windows volumes.
                # This also keeps the temporary installation test path below MAX_PATH.
                import base64
                compact = base64.b32encode(bytes.fromhex(key)).decode("ascii").rstrip("=")
                path = cache/(compact+".mp4")
                files.append(path)
                stored = _cached(path)
                if stored is not None:
                    changed += stored["changed"]
                    protected += stored["protected"]
                    max_delta = max(max_delta,stored["delta"])
                    quality.add(stored.get("quality"),offset+begin,True)
                    reused += 1
                    step(end)
                    continue
                _reserve(cache)
                if scene is None:
                    scene = Scene(stack,shot,library,*dims,fps,fit)
                if blend and successor is None:
                    # Dissolve into a hold of the next first frame. Neither clip loses time.
                    with ExitStack() as nxt:
                        successor = Scene(nxt,timeline[i+1][0],library,*dims,fps,fit).frame(0)
                stage = work/"segment.mp4"
                first_counts = None
                def attempt(target,quantizer):
                    nonlocal first_counts
                    scene.changed = scene.protected = scene.strict_max = 0
                    if quantizer<17:
                        progress(.04+.83*(offset+end)/total,
                                 f"Finare kodning av bild {offset+begin+1}–{offset+end}")
                    scores = _encode(scene,begin,end,length,successor,transition,work,target,encoder,
                                     cues,step if quantizer==17 else lambda _:None,quantizer)
                    if first_counts is None:
                        first_counts = scene.changed,scene.protected,scene.strict_max
                    return scores
                stats = None
                if scene.locked:
                    stats = retain_best(stage,LOCKED_LUMA_LIMIT,attempt)
                    quality.add(stats,offset+begin,False)
                    if stats["retryFailed"]:
                        scene.changed,scene.protected,scene.strict_max = first_counts
                else:
                    attempt(stage,17)
                marker = stage.with_suffix(".json")
                marker.write_text(json.dumps(dict(sha256=_digest(stage),changed=scene.changed,
                                  protected=scene.protected,delta=scene.strict_max,quality=stats)),encoding="ascii")
                stage.replace(path)
                marker.replace(path.with_suffix(".json"))
                changed += scene.changed
                protected += scene.protected
                max_delta = max(max_delta,scene.strict_max)
    return files,dict(reusedSegments=reused,segments=len(files),changedPixels=changed,
                      protectedPixels=protected,maxProtectedDifference=max_delta if protected else None,
                      **quality.metrics())


def _render(kind,params,library,out,progress):
    project = params["project"]
    w,h = params["width"],params["height"]
    valid_size(w,h)
    fps,fit = project["fps"],params.get("fit","contain")
    if min(w,h)<16 or w%2 or h%2 or fit not in ("contain","cover","stretch"):
        raise ValueError("Välj jämna bildmått på minst 16 pixlar och ett giltigt bildläge.")
    limit = params.get("seconds",2 if kind=="preview" else 14400)
    timeline = list(_timeline(project,limit))
    total = sum(row[2] for row in timeline)
    seconds = total/fps
    out.mkdir(exist_ok=True,parents=True)
    cache = HOME/"cache"/"segments"
    cache.mkdir(exist_ok=True,parents=True)
    if not cache.resolve().is_relative_to(HOME):
        raise ValueError("Cachekatalogen måste finnas i studions datamapp.")
    _reserve(cache,int(seconds*1_400_000))
    _reserve(out)
    progress(.01,"Kontrollerar videokodaren")
    nvenc = params.get("encoder")!=SOFTWARE and min(w,h)>=144 and max(w,h)<=4096 and nvenc_ok()
    codec = NVENC if nvenc else SOFTWARE
    captions = _cues(project.get("captions",[]),0,seconds)
    burn = captions if params.get("burn",True) else []
    fallback = None
    with TemporaryDirectory(prefix="render-",dir=cache) as tmp:
        work = Path(tmp)
        try:
            pieces,metrics = _segments(timeline,library,(w,h),fps,fit,burn,work,cache,codec,progress)
        except RuntimeError as err:
            if codec!=NVENC:
                raise
            codec = SOFTWARE
            fallback = str(err)[:200]
            progress(.03,"Provar CPU-kodning efter fel i NVENC")
            pieces,metrics = _segments(timeline,library,(w,h),fps,fit,burn,work,cache,codec,progress)
        wav = work/"mix.wav"
        mix(wav,library,timeline,project.get("audio",[]),total,fps,
            lambda pct:progress(.87+.09*pct,"Mixar ljudspåren"))
        progress(.97,"Sammanfogar bild och ljud")
        _reserve(out,sum(file.stat().st_size for file in pieces))
        manifest = cache/(uuid.uuid4().hex+".ffconcat")
        target = out/("forhandsvisning.mp4" if kind=="preview" else "film.mp4")
        part = out/("."+uuid.uuid4().hex+".mp4")
        try:
            manifest.write_text("ffconcat version 1.0\n"+"".join("file "+p.name+"\n" for p in pieces),encoding="ascii")
            ticks = 90000//fps
            launch(["-protocol_whitelist","file","-f","concat","-safe","1","-i",manifest,"-i",wav,
                    "-map","0:v:0","-map","1:a:0","-c:v","copy","-bsf:v",f"setts=ts=N*{ticks}:duration={ticks}",
                    "-video_track_timescale","90000","-c:a","aac","-b:a","192k","-movflags","+faststart",part],
                   timeout=max(120,int(seconds)))
            info = json.loads(sp.check_output([str(PROBE),"-v","error","-show_streams","-of","json",str(part)],
                               creationflags=FLAGS,timeout=45))
            video,audio = info["streams"][:2]
            if (video["codec_name"]!="h264" or audio["codec_name"]!="aac" or video["pix_fmt"]!="yuv420p"
                    or int(video["nb_frames"])!=total or abs(float(video["duration"])-seconds)>.5/fps
                    or abs(float(audio["duration"])-seconds)>1/fps):
                raise ValueError("Slutkontrollen hittade fel i bild- eller ljudlängden.")
            if captions:
                for extension in ("srt","vtt"):
                    target.with_suffix("."+extension).write_text(subtitles(captions,extension),encoding="utf-8")
            part.replace(target)
        finally:
            manifest.unlink(missing_ok=True)
            part.unlink(missing_ok=True)
    metrics.update(encoder=codec,width=w,height=h,fps=fps,frames=total,duration=seconds,bytes=target.stat().st_size)
    if fallback:
        metrics["fallback"] = fallback
    return {"file":target,"metrics":metrics}


def run(kind:str,params:dict,assets:dict[str,Path],out:Path,progress:Progress) -> dict:
    start = time.perf_counter()
    library = Library(assets)
    cv.setNumThreads(5)
    if kind=="track":
        result = track(params,library,progress)
    elif kind in ("preview","export"):
        result = _render(kind,params,library,Path(out),progress)
    else:
        raise ValueError("Okänd bearbetning för videoarbetaren.")
    result["metrics"]["elapsedSeconds"] = round(time.perf_counter()-start,3)
    progress(1.,"Klar")
    return result
