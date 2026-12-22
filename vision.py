"""Streaming local rush analysis and motion-compensated comparison. No network I/O."""
from __future__ import annotations

import json
import math
import shutil
from contextlib import ExitStack
from pathlib import Path
from typing import Callable

import cv2 as cv
import numpy as np

from render_masks import number
from render_media import HOME, Library, Media, pipe, resize
from server_media import RESERVE, run as ffmpeg, source_args
from vision_pose import Faces, Pose


def _video(library: Library, key: str) -> Media:
    media = library.get(key)
    if media.info["kind"] != "video" or min(media.info["width"], media.info["height"]) < 16:
        raise ValueError("Välj en videofil på minst 16 × 16 pixlar.")
    return media


def _decoder(media: Media, size: tuple[int, int], fps: float, start: float):
    w, h = size
    filters = (f"fps={fps}:start_time=0:eof_action=pass,"
               f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    if media.info["hdr"]:
        filters = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,"
                   "tonemap=hable,zscale=t=bt709:m=bt709:r=tv," + filters)
    return pipe(["-threads", 3, "-ss", f"{start:.8f}", *source_args(media.path),
                 "-map", "0:V:0", "-an", "-sn", "-dn", "-vf", filters,
                 "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"])


def _comparison(target: Path, size: tuple[int, int], fps: float):
    w, h = size
    return pipe(["-f", "rawvideo", "-pixel_format", "bgr24", "-video_size", f"{2*w}x{h}",
                 "-framerate", str(fps), "-i", "pipe:0", "-an", "-c:v", "libx264",
                 "-threads", 4, "-preset", "veryfast", "-crf", 17, "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", target], writing=True)


def _pcm(media: Media, start: float, seconds: float) -> np.ndarray:
    raw = ffmpeg(HOME, "ffmpeg", ["-ss", f"{start:.8f}", *source_args(media.path),
                 "-map", "0:a:0", "-t", f"{seconds:.8f}", "-vn", "-ac", "1",
                 "-af", "aresample=8000:async=1:first_pts=0", "-f", "s16le", "pipe:1"], 45)
    return np.frombuffer(raw, "<i2").astype(np.float32) / 32768


def _audio(source: Media, edited: Media | None, start: float, seconds: float) -> list[dict]:
    """Offsets in ms. Reject silence, ambiguous repeated content and weak matches."""
    if not source.info["audio"]:
        return []
    windows = []
    length = min(8., seconds)
    for t in np.linspace(0, seconds - length, min(3, math.ceil(seconds / 8))):
        x = _pcm(source, start + t, length)
        if not x.size:
            continue
        level = max(1e-6, float(np.sqrt(np.mean(x ** 2))))
        row = dict(time=round(start + float(t), 5), rmsDbfs=round(20 * math.log10(level), 2),
                   peak=round(float(np.max(np.abs(x))), 5), offsetMs=None)
        windows.append(row)
        if not edited or not edited.info["audio"] or level < 1e-4:
            continue
        y = _pcm(edited, t, length)
        n = min(len(x), len(y))
        if n < 1600:
            continue
        margin = min(4000, n // 4)
        match = cv.matchTemplate(y[:n, None], x[margin:n-margin, None], cv.TM_CCOEFF_NORMED).ravel()
        peak = int(match.argmax())
        best = float(match[peak])
        row["correlation"] = round(best, 5)
        match[max(0, peak-160):peak+161] = -1
        if best >= .45 and best - float(match.max()) > .08:
            row["offsetMs"] = (peak - margin) / 8
    return windows


def _motion(frame, previous, dis, grid, before_delta, delta):
    """Estimate backwards flow. Compare changes in the edit relative to source motion."""
    grey = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    row = dict(motionPx=0., dx=0., dy=0., cut=False, meanChange=0.)
    if previous is None:
        return grey, row
    mad = cv.mean(cv.absdiff(grey, previous))[0]
    row["meanChange"] = round(mad, 3)
    if mad > 32:
        hist = lambda im: cv.calcHist([im], [0], None, [32], [0, 256])
        separation = cv.compareHist(hist(grey), hist(previous), cv.HISTCMP_BHATTACHARYYA)
        row["cut"] = separation > .55 or mad > 86
    if row["cut"]:
        return grey, row
    flow = dis.calc(grey, previous, None)
    vectors = flow[::4, ::4].reshape(-1, 2)
    dx, dy = -np.median(vectors, axis=0)
    row.update(dx=round(float(dx), 3), dy=round(float(dy), 3),
               motionPx=round(float(np.mean(np.hypot(vectors[:, 0], vectors[:, 1]))), 3))
    if delta is not None:
        moved = cv.remap(before_delta, grid + flow, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
        # Keep static edits and edits following the source as two valid hypotheses.
        drift = cv.min(cv.absdiff(delta, moved), cv.absdiff(delta, before_delta))
        cells = cv.resize(drift, (8, 8), interpolation=cv.INTER_AREA).mean(axis=2)
        row.update(residual=round(float(cells.mean()), 3), peakCell=round(float(cells.max()), 2),
                   lightJump=round(abs(cv.mean(delta)[1] - cv.mean(before_delta)[1]), 2))
    return grey, row


def _appearance(frame: np.ndarray) -> dict:
    gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    b, g, r, _ = cv.mean(frame)
    half = gray.shape[1] // 2
    return dict(luma=round(cv.mean(gray)[0], 2), shadowShare=round(float((gray < 32).mean()), 4),
                leftMinusRight=round(cv.mean(gray[:, :half])[0] - cv.mean(gray[:, half:])[0], 2),
                redMinusBlue=round(r - b, 2), sharpness=round(float(cv.Laplacian(gray, cv.CV_32F).var()), 2))


def _face_difference(faces, frame, edited):
    if edited is None:
        return None
    h, w = frame.shape[:2]
    changes = []
    for face in faces:
        x, y, x1, y1 = np.round(np.array(face["box"]) * [w, h, w, h]).astype(int)
        # Inset to reduce contamination by deliberate edits along the face boundary.
        dx, dy = (x1 - x) // 5, (y1 - y) // 5
        roi = np.s_[y+dy:y1-dy, x+dx:x1-dx]
        if frame[roi].size:
            changes.append(float(cv.absdiff(frame[roi], edited[roi]).mean()))
    return round(max(changes), 3) if changes else None


def _joint_change(points: np.ndarray, other: np.ndarray, dims: tuple[int, int]) -> dict:
    """Displacements in percent of the frame diagonal, only for jointly visible points."""
    confidence = np.minimum(points[:, 2:], other[:, 2:]).min(axis=1)
    visible = (confidence >= .7) & np.all((points[:, :2] >= 0) & (points[:, :2] <= 1)
                                        & (other[:, :2] >= 0) & (other[:, :2] <= 1), axis=1)
    shifts = np.linalg.norm((points[:, :2] - other[:, :2]) * dims, axis=1) * 100 / math.hypot(*dims)
    torso = [shifts[i] for i in (11, 12, 23, 24) if visible[i]]
    hands = [np.median(shifts[joints]) for side in (0, 1)
             if len(joints := [i for i in range(15 + side, 23, 2) if visible[i]]) >= 2]
    metrics = {}
    if len(torso) >= 3:
        metrics["poseShift"] = round(float(np.median(torso)), 3)
    if hands:
        metrics["handShift"] = round(float(max(hands)), 3)
    return metrics


def _pose(frame, pose, edited=None):
    points = pose.detect(frame, mask=False)
    if points is None:
        return {}
    result = {"joints": points.round(5).tolist()}
    if edited is not None:
        other = pose.detect(edited, mask=False)
        if other is not None:
            result.update(_joint_change(points, other, frame.shape[1::-1]))
    torso = points[[11, 12, 24, 23]]
    if np.min(torso[:, 2:]) > .5:
        centre = torso[:, :2].mean(axis=0)
        inner = centre + .65 * (torso[:, :2] - centre)
        poly = np.round(inner * [frame.shape[1], frame.shape[0]]).astype(np.int32)
        region = cv.fillPoly(np.zeros(frame.shape[:2], np.uint8), [poly], 255)
        if cv.countNonZero(region) >= 100:
            result["torsoRGB"] = [round(c) for c in cv.mean(frame, mask=region)[:3][::-1]]
            result["handNearTorso"] = any(
                min(pt[2:]) > .5 and cv.pointPolygonTest(poly, tuple(pt[:2] * frame.shape[1::-1]), False) >= 0
                for pt in points[15:23])
    return result


def _jpeg(path: Path, image: np.ndarray):
    ok, raw = cv.imencode(".jpg", image, [cv.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise RuntimeError("Referensbilden kunde inte kodas.")
    path.write_bytes(raw.tobytes())


def _mask_hints(row: dict, size: tuple[int, int]) -> dict[str, list]:
    """Untrusted suggestions for the mask editor. Never enable locking automatically."""
    hints = {"face": [], "hands": []}

    def add(layer, lower, upper):
        bounds = np.clip([lower, upper], 0, 1).round(5)
        if np.all((bounds[1] - bounds[0]) * size >= 2):
            hints[layer].append(dict(layer=layer, time=row["time"], type="box", radius=.02,
                                     points=bounds.tolist()))

    if row.get("faces"):
        x, y, x1, y1 = row["faces"][0]["box"]
        w, h = x1 - x, y1 - y
        add("face", [x - w*.13, y - h*.24], [x1 + w*.13, y1 + h*.09])
    if "joints" in row:
        joints = np.asarray(row["joints"])
        for side in range(2):
            group = joints[15 + side:23:2]
            visible = group[group[:, 2:].min(axis=1) > .65, :2]
            if len(visible) >= 2:
                # Expand by a fraction of projected hand length, in isotropic pixels.
                extent = np.linalg.norm(np.ptp(visible, axis=0) * size)
                margin = np.maximum(3., extent * .38) / np.asarray(size)
                add("hands", visible.min(axis=0) - margin, visible.max(axis=0) + margin)
    return hints


class References:
    """Bounded temporal coverage plus extra images around changes and potential defects."""
    def __init__(self, total, fps):
        count = min(9, max(2, math.ceil(total / fps / 2) + 1))
        self.base = set(np.linspace(0, total - 1, count).round().astype(int).tolist())
        self.gap = max(1, round(fps * .25))
        self.frames: dict[int, tuple] = {}
        self.scores: dict[int, float] = {}

    def add(self, i, row, source, edited, issues):
        importance = 120 if row["cut"] else 100 if issues else row["motionPx"] + row["meanChange"] / 4
        if i not in self.base:
            if importance < 1.8:
                return
            # One high activity sample per quarter-second, independent of clip length.
            group = i // self.gap
            other = next((k for k in self.scores if k // self.gap == group), None)
            if other is None and len(self.scores) >= 9:
                other = min(self.scores, key=self.scores.get)
            if other is not None:
                if self.scores[other] >= importance:
                    return
                del self.scores[other], self.frames[other]
            self.scores[i] = importance
        self.frames[i] = (row, source, edited)

    def save(self, out, faces, pose):
        rows, previews = [], []
        for i, (row, frame, edit) in sorted(self.frames.items()):
            row.update(_appearance(frame))
            if faces and "faces" not in row:
                row["faces"] = faces.detect(frame)
            if pose and "joints" not in row:
                row.update(_pose(frame, pose))
            rows.append(row)
            image = frame if edit is None else np.hstack((frame, edit))
            _jpeg(out / f"ref-{i:07d}.jpg", image)
            previews.append(image)
        paired = next(iter(self.frames.values()))[2] is not None
        w, h = previews[0].shape[1::-1]
        scale = min(540 / w, 360 / h)
        w, h = max(205, round(w * scale)), round(h * scale)
        cols = min(len(rows), min(5, 1800 // w))
        sheet = np.full((math.ceil(len(rows) / cols) * (h + 36), cols * (w + 4), 3), 22, np.uint8)
        for i, (row, im) in enumerate(zip(rows, previews)):
            y, x = i // cols * (h + 36), i % cols * (w + 4)
            sheet[y:y+h, x:x+w] = resize(im, w, h, "contain")
            clock = f"{i:02}   {row['time']:.3f} s"
            cv.putText(sheet, clock, (x + 5, y + h + 22), cv.FONT_HERSHEY_SIMPLEX, .56,
                       (231, 236, 243), 1, cv.LINE_AA)
            if paired:
                sheet[y:y+h, x+w//2-1:x+w//2+1] = 22
                if w >= 390:
                    cv.putText(sheet, "ORIGINAL  /  REDIGERAD", (x+w-193, y+h+21),
                               cv.FONT_HERSHEY_SIMPLEX, .43, (185, 203, 151), 1, cv.LINE_AA)
        _jpeg(out / "sheet.jpg", sheet)
        return rows


def _models(warnings):
    loaded = []
    for model, name in ((Faces, "YuNet"), (Pose, "MediaPipe Pose")):
        try:
            loaded.append(model())
        except (OSError, ValueError, ImportError, cv.error):
            warnings.append(f"{name} är inte tillgänglig. Se docs/QUALITY_CONTROL.md.")
            loaded.append(None)
    return loaded


def _findings(row):
    """Candidates for review, never a verdict on identity or realism."""
    found = []
    tests = [("faceMae", 18), ("lightJump", 14), ("residual", 12), ("peakCell", 48),
             ("poseShift", 4), ("handShift", 6)]
    for metric, threshold in tests:
        value = row.get(metric)
        if value is not None and value > threshold:
            found.append(dict(code=metric, frame=row["frame"], time=row["time"], value=value))
    return found


def run(kind: str, params: dict, assets: dict, out: Path, progress: Callable) -> dict:
    # Each queued job runs in its own process. Restore settings for standalone callers.
    threads = cv.getNumThreads()
    try:
        cv.setNumThreads(min(4, threads))
        return _run(kind, params, assets, out, progress)
    finally:
        cv.setNumThreads(threads)


def _run(kind: str, params: dict, assets: dict, out: Path, progress: Callable) -> dict:
    if kind not in {"analyze", "inspect"}:
        raise ValueError("Välj analys eller kvalitetskontroll.")
    library = Library(assets)
    source = _video(library, params.get("assetId"))
    edited = _video(library, params.get("referenceId")) if kind == "inspect" else None
    info = source.info
    start = number(params.get("sourceIn", 0), 0, info["duration"], "inpunkt")
    limit = min(info["duration"] - start, edited.info["duration"] if edited else math.inf)
    seconds = min(limit, number(params.get("seconds", 14400), 1e-6, 14400, "längd"))
    if seconds <= 0:
        raise ValueError("Inpunkten är efter klippets sista bild.")
    rate = (edited or source).info["fps"]
    fps = min(60 if edited else 30, rate)
    count = max(1, round(seconds * fps))
    out.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(out).free < RESERVE + count * (48_000 if edited else 4_000):
        raise ValueError("För lite utrymme för analysen och 15 GiB marginal. Välj ett kortare intervall.")
    warnings, issues, cuts, segments = [], [], [], []
    if rate > fps or info["vfr"] or (edited and edited.info["vfr"]):
        warnings.append("Bildnummer gäller analysens tidslinje. Använd tidskod för originalet.")
    if edited:
        e = edited.info
        if abs(e["width"] * info["height"] / (e["height"] * info["width"]) - 1) > .01:
            warnings.append("Ändrat bildförhållande. Kontrollera beskärning före tolkning av skillnader.")
        if info["audio"] and not e["audio"]:
            warnings.append("Det redigerade klippet saknar originalets ljudspår.")
        if abs(e["duration"] - (info["duration"] - start)) > 1 / fps and "seconds" not in params:
            warnings.append("Olika längd. Endast överlappande tid jämförs.")
    faces, pose = _models(warnings)
    refs = References(count, fps)
    hints: dict[tuple[int, str], list] = {}
    factor = min(1., 640 / max(info["width"], info["height"]))
    w, h = [max(16, 2 * round(info[k] * factor / 2)) for k in ("width", "height")]
    dims = tuple(max(32, round(n * min(1., 256 / max(w, h)))) for n in (w, h))
    grid = np.stack(np.meshgrid(np.arange(dims[0]), np.arange(dims[1])), axis=-1).astype(np.float32)
    dis = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
    face_samples = pose_samples = inspected = residual_count = findings = 0
    sum_motion = sum_residual = 0.
    previous = before_delta = None
    chunk = 3 * w * h
    progress(.01, "Läser bild och ljud")
    with ExitStack() as stack:
        frames = stack.enter_context(_decoder(source, (w, h), fps, start))
        if edited:
            after = stack.enter_context(_decoder(edited, (w, h), fps, 0))
            movie = stack.enter_context(_comparison(out / "comparison.mp4", (w, h), fps))
        journal = stack.enter_context((out / "measurements.jsonl").open("w", encoding="utf-8"))
        for index in range(count):
            raw = frames.read(chunk)
            other = after.read(chunk) if edited else None
            if len(raw) != chunk or (edited and len(other) != chunk):
                if not index:
                    raise ValueError("Ingen fullständig bild vid vald inpunkt.")
                warnings.append("Kortare videoström än angiven speltid. Analysen slutar vid sista hela bild.")
                break
            source_frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            small = cv.resize(source_frame, dims, interpolation=cv.INTER_AREA)
            edit_frame = delta = None
            if edited:
                edit_frame = np.frombuffer(other, np.uint8).reshape(h, w, 3)
                movie.write(np.hstack((source_frame, edit_frame)).data)
                reduced = cv.resize(edit_frame, dims, interpolation=cv.INTER_AREA)
                delta = reduced.astype(np.float32) - small
            previous, row = _motion(small, previous, dis, grid, before_delta, delta)
            before_delta = delta
            row.update(frame=index, time=start if index == 0 else round(start + index / fps, 6))
            if row["cut"]:
                cuts.append(row["time"])
            sum_motion += row["motionPx"]
            if "residual" in row:
                sum_residual += row["residual"]
                residual_count += 1
            if faces and (edited or index % max(1, round(fps / 4)) == 0):
                row["faces"] = faces.detect(source_frame)
                face_samples += int(bool(row["faces"]))
                row["faceMae"] = _face_difference(row["faces"], source_frame, edit_frame)
            if pose and index % max(1, round(fps / 3)) == 0:
                row.update(_pose(source_frame, pose, edit_frame))
                pose_samples += int("joints" in row)
            if not edited and (row.get("faces") or "joints" in row):
                bucket = index * 80 // count
                for layer, boxes in _mask_hints(row, (w, h)).items():
                    if boxes:
                        hints.setdefault((bucket, layer), boxes)
            flagged = _findings(row)
            if flagged:
                findings += len(flagged)
                issues.extend(flagged[:max(0, 20-len(issues))])
                row["issues"] = flagged
                if segments and index == segments[-1]["lastFrame"] + 1:
                    segments[-1]["lastFrame"] = index
                else:
                    segments.append(dict(firstFrame=index, lastFrame=index))
            journal.write(json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n")
            refs.add(index, row, source_frame, edit_frame, flagged)
            inspected += 1
            if index % 8 == 0:
                progress(.01 + .89 * inspected / count, f"Analyserar bild {inspected} av {count}")
    progress(.92, "Jämför ljud och väljer referenser")
    duration = min(seconds, inspected / fps)
    windows = _audio(source, edited, start, duration)
    offsets = [row["offsetMs"] for row in windows if row["offsetMs"] is not None]
    if edited and info["audio"] and edited.info["audio"]:
        if not offsets:
            warnings.append("Ingen säker ljudmatchning. Kontrollera synken manuellt.")
        elif max(map(abs, offsets)) > 1000 / fps:
            warnings.append("Ljudet skiljer mer än en bildruta i minst ett mätfönster.")
    references = refs.save(out, faces, pose)
    if faces and not face_samples:
        warnings.append("Inget ansikte hittades i de mätta rutorna. Kontrollera skyddsmasken manuellt.")
    result = dict(info, kind=kind, sourceIn=start, seconds=duration, sampleFps=fps, frames=inspected,
                  times=[r["time"] for r in references], cuts=cuts[:100], cutCount=len(cuts),
                  motionPx=round(sum_motion / max(1, inspected-1-len(cuts)), 3),
                  faceSamples=face_samples, poseSamples=pose_samples, findings=findings, issues=issues,
                  maskHints=[item for boxes in hints.values() for item in boxes],
                  audioOffsetMs=float(np.median(offsets)) if offsets else None,
                  meanResidual=round(sum_residual / residual_count, 4) if residual_count else None,
                  warnings=warnings)
    report = dict(result, cuts=cuts, segments=segments, references=references,
                  comparison=edited.info if edited else None, canvas=[w, h], motionSize=dims,
                  audioWindows=windows, measurements="measurements.jsonl")
    (out / "analysis.json").write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2),
                                       encoding="utf-8")
    progress(1., "Analys klar")
    return {"analysis": result, "file": out / "sheet.jpg"}
