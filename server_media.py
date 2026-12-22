"""Local media ingest. Never use a client-supplied path, demuxer or filter."""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import os
import shutil
import subprocess
import uuid
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageOps

MAX_UPLOAD = 4 * 1024**3
RESERVE = 15 * 1024**3
LIMIT_SECONDS = 4 * 60 * 60
VIDEO = {".mp4": "mov", ".mov": "mov", ".webm": "matroska", ".m4v": "mov"}
AUDIO = {".wav": "wav", ".mp3": "mp3", ".m4a": "mov"}
STILL = {".png": "PNG", ".jpeg": "JPEG", ".jpg": "JPEG", ".bmp": "BMP", ".webp": "WEBP"}
FORMATS = VIDEO | AUDIO | STILL


def safe_name(name: str) -> str:
    if (not name or len(name) > 245 or name.strip() != name
            or any(c in name for c in r'\/:*?"<>|') or any(ord(c) < 32 for c in name)
            or Path(name).suffix.lower() not in FORMATS):
        raise ValueError("Välj MP4, MOV, WebM, JPG, PNG, BMP, WebP, WAV, M4A eller MP3 med ett vanligt filnamn.")
    return name


def safe_file(root: Path, rel: str) -> Path:
    """Resolve and confine even when Windows junctions are present."""
    path = (root / rel).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise FileNotFoundError("Resursen saknas. Importera filen på nytt.")
    return path


def store_original(home: Path, stream, name: str, expected: int | None):
    safe_name(name)
    if expected is not None and not 0 < expected <= MAX_UPLOAD:
        raise ValueError("Filen är tom eller överstiger 4 GiB.")
    folder = home / "data" / "media"
    folder.mkdir(parents=True, exist_ok=True)
    if not folder.resolve().is_relative_to(home.resolve()):
        raise ValueError("Mediemappen ligger utanför studion.")
    asset_id = uuid.uuid4().hex
    target = folder / (asset_id + Path(name).suffix.lower())
    stage = target.with_suffix(".part")
    size, digest = 0, hashlib.sha256()
    try:
        if shutil.disk_usage(folder).free < RESERVE + (expected or 0):
            raise ValueError("För lite utrymme. Minst 15 GiB måste finnas kvar.")
        with stage.open("xb") as fp:
            while block := stream.read(1024 * 1024):
                size += len(block)
                if size > MAX_UPLOAD or (expected is not None and size > expected):
                    raise ValueError("Filen överskrider angiven storlek.")
                if size % (16 * 1024**2) == 0 and shutil.disk_usage(folder).free < RESERVE:
                    raise ValueError("För lite utrymme för importen.")
                digest.update(block)
                fp.write(block)
        if not size or (expected is not None and size != expected):
            raise ValueError("Överföringen är ofullständig.")
        stage.replace(target)
    finally:
        stage.unlink(missing_ok=True)
    return asset_id, target, digest.hexdigest()


def tool(home, name):
    if name not in ("ffmpeg", "ffprobe"):
        raise ValueError("Okänt medieverktyg.")
    base = Path(__file__).resolve().parent
    active_home = Path(os.environ.get("FILMSTUDIO_HOME") or base).resolve()
    for root in (home, active_home, base):
        candidate = root / "tools" / (name + ".exe")
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError(f"{name} saknas. Kör start.cmd --repair.")


def run(home, binary, args, timeout, stdout=subprocess.PIPE):
    try:
        return subprocess.run(
            [tool(home, binary), "-hide_banner", "-v", "error", *args],
            stdout=stdout, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=timeout, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        ).stdout
    except subprocess.TimeoutExpired as e:
        raise ValueError(f"{binary} tog för lång tid. Prova ett kortare klipp.") from e
    except subprocess.CalledProcessError as e:
        raise ValueError(f"{binary} kunde inte läsa mediefilen. Kontrollera filformat och att filen är hel.") from e


def source_args(path: Path):
    # Forbid auto-detection of concat, playlists and protocols.
    return ["-protocol_whitelist", "file,pipe", "-f", FORMATS[path.suffix.lower()], "-i", str(path)]


def rate(value):
    try:
        return round(float(Fraction(value)), 6)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def probe(home, path):
    ext = path.suffix.lower()
    if ext in STILL:
        try:
            with Image.open(path, formats=[STILL[ext]]) as image:
                if image.width * image.height > 32_000_000 or getattr(image, "is_animated", False):
                    raise ValueError("Välj en stillbild med högst 32 megapixlar.")
                upright = ImageOps.exif_transpose(image)
                upright.load()
                return dict(kind="image", width=upright.width, height=upright.height, duration=0,
                            fps=0, rotation=0, hdr=False, vfr=False, audio=False)
        except (OSError, Image.DecompressionBombError) as e:
            raise ValueError("Bildens innehåll motsvarar inte filformatet.") from e
    info = json.loads(run(home, "ffprobe", [
        "-show_entries", "format=duration,start_time:stream=codec_type,codec_name,width,height,avg_frame_rate,"
        "r_frame_rate,color_transfer,start_time,sample_rate:stream_side_data=rotation:stream_disposition=attached_pic",
        "-of", "json", *source_args(path)], 45))
    streams = info.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    duration = float(info.get("format", {}).get("duration", 0))
    if not 0 < duration <= LIMIT_SECONDS:
        raise ValueError("Kunde inte läsa klipplängden eller så är filmen längre än fyra timmar.")
    if not video and audio:
        return dict(kind="audio", duration=duration, width=0, height=0, audio=True,
                    rotation=0, fps=0, hdr=False, vfr=False, codec=audio["codec_name"])
    if not video or ext not in VIDEO:
        raise ValueError("Innehållet matchar inte ett tillåtet filformat.")
    rot = next((round(float(r["rotation"])) % 360 for r in video.get("side_data_list", []) if "rotation" in r), 0)
    w, h = video.get("width", 0), video.get("height", 0)
    if rot in (90, 270):
        w, h = h, w
    fps, nominal = rate(video.get("avg_frame_rate")), rate(video.get("r_frame_rate"))
    if not 0 < w * h <= 36_000_000 or not 0 < (fps or nominal) <= 300:
        raise ValueError("Videons upplösning eller bildfrekvens stöds inte.")
    return dict(kind="video", duration=duration, width=w, height=h, fps=fps or nominal,
                rotation=rot, hdr=video.get("color_transfer") in {"smpte2084", "arib-std-b67"},
                vfr=bool(fps and nominal and abs(fps - nominal) > 0.1), audio=bool(audio),
                videoStart=float(video.get("start_time", 0)), audioStart=float((audio or {}).get("start_time", 0)),
                codec=video["codec_name"])


def time_map(home, path, dest, info):
    """Keep actual packet PTS sorted into presentation order, including start offset."""
    packet_list = dest.with_suffix(".pts")
    try:
        with packet_list.open("wb") as fd:
            run(home, "ffprobe", [
                "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                "-of", "csv=p=0", *source_args(path)], 180, stdout=fd)
        if packet_list.stat().st_size > 64 * 1024**2:
            raise ValueError("Klippet har för många tidsstämplar för en säker import.")
        stamps = []
        with packet_list.open(encoding="utf-8", errors="ignore") as data:
            for line in data:
                try:
                    value = float(line.split(",")[0])
                    if math.isfinite(value):
                        stamps.append(round(value * 1_000_000))
                except ValueError:
                    continue
        stamps.sort()
        if not stamps:
            raise ValueError("Videon saknar läsbara tidsstämplar.")
        if len(stamps) > 2:
            target = 1_000_000 / info["fps"]
            info["vfr"] = info["vfr"] or any(
                abs((b - a) - target) > max(1500, target * .05) for a, b in zip(stamps, stamps[1:]))
        with gzip.open(dest, "wt", encoding="utf-8") as file:
            json.dump({"unit": "us", "presentationTimestamps": stamps, "proxyFps": info["proxyFps"],
                       "videoStart": info["videoStart"], "audioStart": info["audioStart"]}, file)
        info["frames"] = len(stamps)
    finally:
        packet_list.unlink(missing_ok=True)


def ingest(home: Path, path: Path, asset_id: str, name: str, digest=None, *, proxy=True):
    """Process only studio-owned media. Derivatives have their own namespace."""
    info = probe(home, path)
    folder = home / "data" / "proxies"
    folder.mkdir(exist_ok=True, parents=True)
    if not folder.resolve().is_relative_to(home.resolve()):
        raise ValueError("Proxykatalogen ligger utanför studion.")
    thumb = folder / (asset_id + ".jpg")
    preview = folder / (asset_id + ".mp4")
    timing = folder / (asset_id + ".json.gz")
    info.update(id=asset_id, name=name, size=path.stat().st_size, warnings=[],
                hasAudio=info.pop("audio"), url=f"/api/assets/{asset_id}/play", thumb="")
    if info["hdr"]:
        info["warnings"].append("HDR-källa. SDR-proxyn och exporten kan visa andra färger och högdagrar.")
    playable = path
    try:
        if info["kind"] == "image":
            with Image.open(path) as raw:
                image = ImageOps.exif_transpose(raw).convert("RGB")
                if path.suffix.lower() == ".bmp":
                    playable = preview.with_suffix(".png")
                    image.save(playable)
                image.thumbnail((360, 240))
                image.save(thumb, quality=86)
        elif info["kind"] == "video":
            use_proxy = proxy or info["codec"] != "h264" or path.suffix.lower() != ".mp4"
            info["proxyFps"] = min((24, 25, 30, 50, 60), key=lambda x: abs(x - info["fps"])) if use_proxy else info["fps"]
            time_map(home, path, timing, info)
            if info["vfr"]:
                info["warnings"].append("Variabel bildfrekvens. Originalets tidsstämplar har sparats.")
            if info["rotation"]:
                info["warnings"].append(f"Mobilrotation {info['rotation']}° har beaktats.")
            if use_proxy:
                if shutil.disk_usage(folder).free < RESERVE + int(info["duration"] * 950_000):
                    raise ValueError("För lite diskutrymme för en redigeringsproxy och 15 GiB marginal.")
                run(home, "ffmpeg", ["-y", *source_args(path), "-map", "0:v:0", "-map", "0:a:0?",
                    "-map_metadata", "-1", "-map_chapters", "-1", "-vf",
                    f"fps={info['proxyFps']},scale=w='min(1280,iw)':h='min(1280,ih)':"
                    "force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                    "-c:v", "libx264", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M",
                    "-threads", "4", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-ar", "48000",
                    "-movflags", "+faststart", str(preview)], max(120, int(info["duration"] * 4)))
                playable = preview
            run(home, "ffmpeg", ["-y", *source_args(playable), "-frames:v", "1",
                "-vf", "scale=360:240:force_original_aspect_ratio=decrease", "-q:v", "3", str(thumb)], 45)
            if not thumb.is_file():
                raise ValueError("Första bildrutan kunde inte läsas.")
        elif path.suffix.lower() != ".mp3" and (path.suffix.lower() != ".wav" or info["codec"] != "pcm_s16le"):
            playable = preview.with_suffix(".m4a")
            run(home, "ffmpeg", ["-y", *source_args(path), "-map", "0:a:0", "-c:a", "aac",
                "-b:a", "192k", "-ac", "2", "-ar", "48000", str(playable)], max(120, int(info["duration"])))
        else:
            run(home, "ffmpeg", [*source_args(path), "-map", "0:a:0", "-t", "1", "-f", "null", "-"], 30)
        if info["kind"] != "audio":
            info["thumb"] = f"/api/assets/{asset_id}/thumb"
        def relative(p):
            return str(p.resolve().relative_to(home)) if p.is_file() else None
        return dict(id=asset_id, display=info, path=relative(path), proxy=relative(playable),
                    thumb=relative(thumb), timing=relative(timing), sha256=digest or file_digest(path))
    except Exception:
        for derivative in (thumb, preview, timing, preview.with_suffix(".m4a"), preview.with_suffix(".png")):
            derivative.unlink(missing_ok=True)
        raise


def file_digest(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()
