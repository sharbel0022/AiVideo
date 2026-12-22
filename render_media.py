"""Limited local decoders. No project data is ever a path, command or filter."""
from __future__ import annotations

import hashlib
import math
import os
import subprocess as sp
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from tempfile import TemporaryFile

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

from render_masks import number
from server_media import FORMATS, probe, source_args

BASE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("FILMSTUDIO_HOME") or BASE).resolve()
FLAGS = getattr(sp,"CREATE_NO_WINDOW",0)


def _tool(filename):
    local = HOME/"tools"/filename
    return local if local.is_file() else BASE/"tools"/filename


FF,PROBE = _tool("ffmpeg.exe"),_tool("ffprobe.exe")
COMMAND = [str(FF),"-hide_banner","-nostdin","-v","error","-y"]


def _error(fp) -> str:
    fp.seek(0)
    return fp.read(1500).decode("utf-8","replace").strip()


def launch(args, cwd=None, timeout=600, stdout=sp.DEVNULL):
    with TemporaryFile() as err:
        result = sp.run([*COMMAND,*map(str,args)],stdin=sp.DEVNULL,stderr=err,
                        stdout=stdout,cwd=cwd,timeout=timeout,creationflags=FLAGS)
        if result.returncode:
            raise RuntimeError(f"FFmpeg kunde inte slutföra bearbetningen. {_error(err)}")
        return result.stdout


@contextmanager
def pipe(args, writing=False, cwd=None):
    """Stop only the child process this operation created, including on exceptions."""
    with TemporaryFile() as err:
        proc = sp.Popen([*COMMAND,*map(str,args)],cwd=cwd,stderr=err,creationflags=FLAGS,
                        stdin=sp.PIPE if writing else sp.DEVNULL,
                        stdout=sp.DEVNULL if writing else sp.PIPE)
        stream = proc.stdin if writing else proc.stdout
        try:
            yield stream
            if writing:
                stream.close()
                if proc.wait(timeout=120):
                    raise RuntimeError(f"Videokodningen misslyckades. {_error(err)}")
            elif proc.poll() not in (0,None):
                raise RuntimeError(f"Videokällan kunde inte avkodas. {_error(err)}")
        except BrokenPipeError as e:
            raise RuntimeError(f"FFmpeg avbröt strömmen. {_error(err)}") from e
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)
            if not stream.closed:
                stream.close()


@dataclass(frozen=True)
class Media:
    path: Path
    info: dict

    @cached_property
    def digest(self):
        with self.path.open("rb") as f:
            return hashlib.file_digest(f,"sha256").hexdigest()

    def visual(self) -> "Media":
        if self.info["kind"]=="audio":
            raise ValueError("Välj en bild eller film till bildspåret.")
        return self

    def scaled(self, width:int, height:int, fit:str) -> tuple[int,int]:
        w,h = self.info["width"],self.info["height"]
        if fit=="stretch":
            return width,height
        factor = (max if fit=="cover" else min)(width/w,height/h)
        factor = min(factor,8192/max(w,h),math.sqrt(16_777_216/(w*h)))
        return max(1,round(w*factor)),max(1,round(h*factor))


class Library:
    def __init__(self,assets):
        self.assets = assets
        self.opened:dict[str,Media] = {}

    def get(self,asset_id:str|None) -> Media:
        if not isinstance(asset_id,str) or asset_id not in self.assets:
            raise ValueError("Resurs saknas i projektet. Koppla ditt klipp till en importerad fil.")
        if asset_id not in self.opened:
            path = Path(self.assets[asset_id])
            if not path.is_absolute() or path.suffix.lower() not in FORMATS or not path.is_file():
                raise ValueError("Resursfilen saknas. Importera den på nytt.")
            self.opened[asset_id] = Media(path,probe(HOME,path))
        return self.opened[asset_id]


def resize(img:np.ndarray,w:int,h:int,fit:str) -> np.ndarray:
    old_h,old_w = img.shape[:2]
    if (old_w,old_h)==(w,h):
        return img
    if fit=="stretch":
        return cv.resize(img,(w,h),interpolation=cv.INTER_LANCZOS4)
    if fit=="cover":
        cw = min(old_w,max(1,round(old_h*w/h)))
        ch = min(old_h,max(1,round(old_w*h/w)))
        x,y = (old_w-cw)//2,(old_h-ch)//2
        crop = img[y:y+ch,x:x+cw]
        return crop if (cw,ch)==(w,h) else cv.resize(crop,(w,h),interpolation=cv.INTER_CUBIC)
    if (old_w,old_h)!=(w,h) and old_w!=w and old_h!=h:
        scale = min(w/old_w,h/old_h)
        old_w,old_h = max(1,round(old_w*scale)),max(1,round(old_h*scale))
        img = cv.resize(img,(old_w,old_h),interpolation=cv.INTER_CUBIC)
    x,y = (w-old_w)//2,(h-old_h)//2
    return cv.copyMakeBorder(img,y,h-old_h-y,x,w-old_w-x,cv.BORDER_CONSTANT,value=(0,0,0))


@dataclass(frozen=True)
class Ramp:
    duration:float
    start:float
    end:float

    @classmethod
    def from_shot(cls,shot:dict) -> "Ramp":
        edit = shot.get("edit") or {}
        speed = number(edit.get("speed",1),.01,16,"hastighet")
        return cls(number(shot["duration"],1e-6,14400,"klipplängd"),speed,
                   number(edit.get("endSpeed",speed),.01,16,"sluthastighet"))

    def source(self,seconds):
        """Integral of a linear speed ramp. Same clock for samples and frames."""
        return seconds*(self.start+.5*(self.end-self.start)*seconds/self.duration)


class Reader:
    """Sequential BGR decoding in presentation time. Backward reads are chunked
    to avoid retaining an entire clip in memory. Stills use EXIF orientation."""
    def __init__(self, media:Media, dims:tuple[int,int], fps:int, loop="freeze"):
        self.media = media.visual()
        self.w,self.h = dims
        self.fps = fps
        self.loop = loop
        self.prev = -1
        self.image = None
        self.input = None
        self.reverse:dict[int,np.ndarray] = {}
        self.count = max(1,round(media.info["duration"]*fps))
        if media.info["kind"]=="image":
            with Image.open(media.path) as im:
                bgr = cv.cvtColor(np.asarray(ImageOps.exif_transpose(im).convert("RGB")),cv.COLOR_RGB2BGR)
                self.image = cv.resize(bgr,dims,interpolation=cv.INTER_LANCZOS4)

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.close()

    def close(self):
        if self.input is not None:
            current,self.input = self.input,None
            current.__exit__(None,None,None)

    def _open(self,at:int):
        self.close()
        seek = ["-ss",f"{at/self.fps:.9f}"] if at else []
        # fps runs before scale so VFR material follows its decoded PTS.
        vf = f"fps={self.fps}:start_time=0:eof_action=pass,scale={self.w}:{self.h}:flags=bicubic,setsar=1"
        if self.media.info.get("hdr"):
            vf = "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable,zscale=t=bt709:m=bt709:r=tv,"+vf
        self.input = pipe([*seek,"-threads",4,*source_args(self.media.path),"-map","0:V:0","-an","-sn","-dn",
                           "-vf",vf,"-pix_fmt","bgr24","-f","rawvideo","pipe:1"])
        self.stream = self.input.__enter__()
        self.prev = at-1

    def _read_to(self,index):
        size = self.w*self.h*3
        while self.prev<index:
            raw = self.stream.read(size)
            if len(raw)!=size:
                self.close()
                if raw or self.image is None:
                    raise ValueError("Videon saknar en fullständig bild vid vald inpunkt.")
                self.prev = index
                break
            self.image = np.frombuffer(raw,np.uint8).reshape((self.h,self.w,3))
            self.prev += 1
        return self.image

    def at(self,index:int) -> np.ndarray:
        if self.media.info["kind"]=="image":
            return self.image
        if self.loop=="loop":
            index = index%self.count
        elif self.loop=="reverse" and self.count>1:
            phase = index%(2*self.count-2)
            index = phase if phase<self.count else 2*self.count-2-phase
        else:
            index = min(index,self.count-1)
        if index==self.prev and self.image is not None:
            return self.image
        if index<self.prev:
            if index not in self.reverse:
                start = max(0,index-max(1,min(48,48_000_000//(self.w*self.h*3))))
                self.reverse.clear()
                self._open(start)
                for pos in range(start,index+1):
                    self.reverse[pos] = self._read_to(pos)
            return self.reverse[index]
        if self.input is None or index-self.prev>self.fps*2:
            # Preroll one second so seeking into the last VFR frame can still hold it.
            self._open(max(0,index-self.fps))
        return self._read_to(index)
