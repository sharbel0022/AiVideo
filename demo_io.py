"""Reproducible, local Filmverkstan demonstration. No network or user media needed."""

import contextlib
import os
from pathlib import Path
import subprocess
import wave

import cv2 as cv
import numpy as np

from demo_art import FPS, H, TAU, W, actor, over, room, source

BASE=Path(__file__).resolve().parent
HOME=Path(os.environ.get("FILMSTUDIO_HOME") or BASE).resolve()
OUT=HOME/"exports"/"demo"
TOOLS=HOME/"tools"
FFMPEG=TOOLS/"ffmpeg.exe"
PROBE=TOOLS/"ffprobe.exe"
RATE=48000


def ffargs():
    return [str(FFMPEG),"-v","error","-nostdin","-y","-filter_threads","2"]


def run(args: list,timeout=120):
    return subprocess.run(args,capture_output=True,check=True,timeout=timeout).stdout


def save(name:str,arr:np.ndarray):
    a=arr[:,:,::-1] if arr.ndim==3 else arr
    ext=Path(name).suffix
    ok,buf=cv.imencode(ext,a)
    if not ok:
        raise RuntimeError(f"Bilden {name} kunde inte kodas.")
    (OUT/name).write_bytes(buf.tobytes())


def save_audio(name:str,data:np.ndarray):
    samples=np.clip(data,-.98,.98)
    with wave.open(str(OUT/name),"wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((samples*32767).astype("<i2").tobytes())


def tone(t,freq,decay):
    attack=np.clip(t/.012,0,1)
    return attack*np.exp(-np.maximum(t,0)/decay)*(np.sin(t*TAU*freq)+.35*np.sin(t*TAU*freq*2.002)+.22*np.sin(t*TAU*freq*3.98))


def roomtone():
    t=np.arange(8*RATE)/RATE
    air=np.random.default_rng(16).normal(0,.0018,len(t))
    clock=sum(.011*tone(t-i-.19,644 if i%2 else 781,.026) for i in range(8))
    key=sum(.059*tone(t-1.42-.08*i,f,.23) for i,f in enumerate((2200,1519,1980)))
    return (air+clock+key)*np.clip(t*10,0,1)*np.clip((8-t)*10,0,1)


@contextlib.contextmanager
def encode(name:str,gray=False,sound=None,width=W,height=H):
    target=OUT/name
    temp=target.with_suffix(".writing.mp4")
    arg=ffargs()+["-f","rawvideo","-pix_fmt","gray" if gray else "rgb24","-s",f"{width}x{height}","-r",str(FPS),"-i","pipe:0"]
    if sound:
        arg+=["-i",str(OUT/sound),"-c:a","aac","-b:a","192k"]
    arg+=["-c:v","libx264","-preset","veryfast","-threads","3","-pix_fmt","yuv420p","-crf","4" if gray else "15","-movflags","+faststart",str(temp)]
    with subprocess.Popen(arg,stdin=subprocess.PIPE) as p:
        try:
            yield lambda frame:p.stdin.write(np.ascontiguousarray(frame))
        except BaseException:
            p.kill()
            raise
        finally:
            p.stdin.close()
        if p.wait(timeout=45):
            raise RuntimeError(f"FFmpeg kunde inte koda {name}.")
    temp.replace(target)


def prepare():
    """Render eight seconds of sample footage plus three independent, aligned mattes."""
    save_audio("source.wav",roomtone())
    names=("original.mp4","mask.mp4","person.mp4","protect.mp4")
    with contextlib.ExitStack() as stack:
        writers=[stack.enter_context(encode(n,i!=0,None if i else "source.wav")) for i,n in enumerate(names)]
        for idx in range(FPS*8):
            img,mask,person,guard,_=source(idx/FPS)
            if cv.countNonZero(cv.bitwise_and(mask,guard)):
                raise AssertionError("Plaggmasken överlappar skyddsmasken.")
            for write,data in zip(writers,[img,mask,person,guard]):
                write(data)
            if idx==5*FPS:
                fabric,skin,_=actor(idx/FPS,True)
                save("reference.png",over(over(room(),fabric),skin))
                save("original.png",img)
                save("mask.png",mask)
                save("person.png",person)
                save("protect.png",guard)
    print("Källfilm och masker sparade.",flush=True)
