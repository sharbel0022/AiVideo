"""Sample-aligned native audio mixdown, UTF-8 captions, local libass shaping."""
from __future__ import annotations

import html
import re
import wave
from pathlib import Path

import numpy as np

from render_masks import number
from render_media import Library, Ramp, pipe, source_args

RATE = 48000


def _stamp(seconds,format):
    scale = 100 if format=="ass" else 1000
    elapsed,fraction = divmod(round(seconds*scale),scale)
    hours,s = divmod(elapsed,3600)
    minutes,s = divmod(s,60)
    if format=="ass":
        return f"{hours}:{minutes:02d}:{s:02d}.{fraction:02d}"
    mark = "," if format=="srt" else "."
    return f"{hours:02d}:{minutes:02d}:{s:02d}{mark}{fraction:03d}"


def subtitles(captions:list[dict], format:str, width:int=1280, height:int=720):
    if format not in ("vtt","srt","ass"):
        raise ValueError("Välj SRT, VTT eller ASS.")
    header = "WEBVTT\n\n" if format=="vtt" else ""
    if format=="ass":
        size = max(13,round(min(height*.064,width*.062)))
        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Text,Segoe UI,{size},&H00FFFFFF,&H00FFFFFF,&H180B0806,&H77000000,-1,0,0,0,100,100,0,0,1,{max(1,size*.059):.1f},{max(.5,size*.027):.1f},2,{round(width*.05)},{round(width*.05)},{round(height*.067)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    result = [header]
    for i,c in enumerate(sorted(captions,key=lambda c:c["start"]),1):
        a,b = _stamp(c["start"],format),_stamp(c["end"],format)
        text = re.sub(r"[\n\r]+","\n",c["text"].replace("\x00","").strip())
        if format=="ass":
            # Never pass cue text through FFmpeg's filter parser or ASS override tags.
            text = text.translate(str.maketrans({"\\":"＼","{":"｛","}":"｝","\n":r"\N"}))
            result.append(f"Dialogue: 0,{a},{b},Text,,0,0,0,,{text}\n")
        else:
            index = f"{i}\n" if format=="srt" else ""
            result.append(f"{index}{a} --> {b}\n{html.escape(text,quote=False)}\n\n")
    return "".join(result)


def _add(stem,media,options,start,count,source_in,ramp):
    """Stream source audio through the same monotone integral as video.
    A speed change is varispeed (pitch follows speed). Memory bounded per block."""
    if options.get("mute") or not media.info["audio"] or count<=0:
        return
    gain = number(options.get("volume",1),0,8,"volym")
    fade = min(count//2,round(number(options.get("fade",0),0,14400,"toning")*RATE))
    if not gain:
        return
    source_time = source_in + media.info.get("videoStart",0) - media.info.get("audioStart",0)
    seek = max(0,source_time)
    off = round((source_time-seek)*RATE)
    args = ["-ss",f"{seek:.9f}",*source_args(media.path),"-map","0:a:0","-vn","-sn","-dn",
            "-ac",2,"-ar",RATE,"-f","f32le","pipe:1"]
    previous = np.empty((0,2),dtype=np.float32)
    consumed = 0
    with pipe(args) as stream:
        for i in range(0,count,24000):
            j = min(i+24000,count)
            idx = np.arange(i,j,dtype=np.float64)
            positions = ramp.source(idx/RATE)*RATE + off
            wanted = int(np.ceil(positions[-1]))+1-consumed
            data = np.frombuffer(stream.read(max(0,wanted)*8),dtype="<f4").reshape(-1,2)
            if not len(data) and not len(previous) and wanted>0:
                break
            block = np.concatenate((previous,data))
            if not len(block):
                continue
            axis = np.arange(consumed-len(previous),consumed+len(data))
            mixed = np.stack([np.interp(positions,axis,block[:,channel],left=0,right=0)
                             for channel in (0,1)],axis=1)
            if fade:
                mixed *= np.minimum(1,np.minimum(idx,count-1-idx)/fade)[:,None]
            stem[start+i:start+j] += mixed * gain
            previous = block[-2:].copy()
            consumed += len(data)
            if len(data)<wanted:
                break


def _envelope(voice, samples, previous):
    """10 ms voice activity blocks, fast attack, gentle ~250 ms release."""
    levels = np.max(np.abs(voice).reshape(-1,480,2),axis=(1,2))
    knots = [previous]
    for value in levels:
        goal = .26 if value>.022 else 1.
        knots.append(knots[-1]+(goal-knots[-1])*(.6 if goal<knots[-1] else .04))
    return np.interp(np.arange(samples),np.arange(len(knots))*480,knots),knots[-1]


def mix(wav:Path, library:Library, timeline:list, layers:list, frames:int, fps:int, progress):
    """Disk-backed stereo stems. Supports projects larger than available memory."""
    samples = frames*RATE//fps
    records = []
    for shot,start,count in timeline:
        records.append(("plain",shot["sourceAssetId"],shot.get("edit") or {},start*RATE//fps,
                        count*RATE//fps,shot.get("sourceIn",0),Ramp.from_shot(shot)))
    for layer in layers:
        start = round(number(layer["start"],0,14400,"starttid")*RATE)
        length = number(layer["duration"],1e-6,14400,"ljudlängd")
        count = min(samples-start,round(length*RATE))
        if count>0:
            group = "voice" if layer["track"]=="voice" else ("duck" if layer.get("duck") else "plain")
            records.append((group,layer["assetId"],layer,start,count,layer.get("sourceIn",0),Ramp(length,1,1)))
    stems = {}
    try:
        # Create only selected stems. Windows won't delete a file while mapped.
        for i,(group,asset,opt,start,count,source,ramp) in enumerate(records):
            progress(i/max(1,len(records)))
            if opt.get("mute"):
                continue
            media = library.get(asset)
            if not media.info["audio"]:
                continue
            if group not in stems:
                stems[group] = np.memmap(wav.with_suffix("."+group),dtype="<f4",mode="w+",shape=(samples,2))
            _add(stems[group],media,opt,start,count,number(source,0,14400,"ljudinpunkt"),ramp)
        with wave.open(str(wav),"wb") as file:
            file.setparams((2,2,RATE,0,"NONE",""))
            previous = 1.
            for i in range(0,samples,RATE):
                n = min(RATE,samples-i)
                out = np.zeros((n,2),np.float32)
                if "plain" in stems:
                    out += stems["plain"][i:i+n]
                multiplier = 1.
                if "voice" in stems:
                    voice = np.array(stems["voice"][i:i+n])
                    out += voice
                    if "duck" in stems:
                        gain,previous = _envelope(np.pad(voice,((0,RATE-n),(0,0))),n,previous)
                        multiplier = gain[:,None]
                if "duck" in stems:
                    out += stems["duck"][i:i+n]*multiplier
                file.writeframesraw((np.nan_to_num(out).clip(-1,1)*32767).astype("<i2").tobytes())
    finally:
        for stem in stems.values():
            stem._mmap.close()
