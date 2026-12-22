"""Known scene boundaries, flash times and audio lags, using only synthetic media."""
import json
from pathlib import Path

import cv2 as cv
import numpy as np
import pytest

from render_media import launch, Library
import vision


def clip(folder, name, frames, delay=0, silence=False):
    height, width = frames.shape[1:3]
    target = folder / (name + ".mp4")
    raw = target.with_suffix(".bgr")
    frames.tofile(raw)
    # A deterministic wide-band signal permits unambiguous correlation.
    signal = np.random.default_rng(42).standard_normal(len(frames) * 320) * 2500
    if silence:
        signal.fill(0)
    pcm = target.with_suffix(".pcm")
    np.pad(signal.astype("<i2"), (delay * 8, 0))[:len(signal)].tofile(pcm)
    launch(["-f", "rawvideo", "-pixel_format", "bgr24", "-video_size", f"{width}x{height}",
            "-framerate", 25, "-i", raw, "-f", "s16le", "-ar", 8000, "-i", pcm,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", 10, "-c:a", "aac", target])
    return target


def check(folder, original, edited=None, **options):
    params = dict(assetId="source", **options)
    assets = {"source": original}
    if edited:
        params["referenceId"] = "output"
        assets["output"] = edited
    progress = []
    result = vision.run("inspect" if edited else "analyze", params, assets,
                        folder, lambda fraction, message: progress.append(fraction))
    assert progress[-1] == 1 and progress == sorted(progress)
    assert Path(result["file"]) == folder / "sheet.jpg"
    assert cv.imread(str(result["file"])) is not None
    raw = (folder / "analysis.json").read_text(encoding="utf-8")
    assert str(original.name) not in raw and str(folder) not in raw
    report = json.loads(raw)
    assert result["analysis"]["times"] == report["times"]
    assert len(report["times"]) == len(list(folder.glob("ref-*.jpg")))
    return report


def test_adaptive_cut_and_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("FILMSTUDIO_YUNET", str(tmp_path / "missing.onnx"))
    frames = np.full((75, 120, 160, 3), 30, np.uint8)
    frames[20:] = 190
    frames[55:] = 25
    report = check(tmp_path, clip(tmp_path, "råfilm", frames), seconds=2)
    assert report["frames"] == 50 and report["sampleFps"] == 25
    assert report["width"] == 160 and report["height"] == 120
    assert report["cuts"] == [0.8]
    assert 0.8 in report["times"] and max(report["times"]) < 2
    assert report["audio"] and report["faceSamples"] == 0
    assert any("YuNet" in warning for warning in report["warnings"])


def test_timed_flash_and_audio_shift(tmp_path):
    frames = np.full((50, 120, 160, 3), 50, np.uint8)
    original = clip(tmp_path, "tom", frames)
    frames[17] = 230
    modified = clip(tmp_path, "blixt", frames, delay=120)
    report = check(tmp_path, original, modified)
    assert abs(report["audioOffsetMs"] - 120) < 3
    assert any(i["frame"] == 17 and i["time"] == .68 for i in report["issues"])
    assert report["findings"] >= 2 and report["meanResidual"] > 4
    comparison = Library({"c": tmp_path / "comparison.mp4"}).get("c").info
    assert comparison["fps"] == 25 and comparison["duration"] == pytest.approx(2, abs=.05)
    assert comparison["width"] == 2 * comparison["height"] * 4 / 3


def test_constant_grade_and_silence(tmp_path):
    frames = np.full((50, 120, 160, 3), 80, np.uint8)
    source = clip(tmp_path, "mörk", frames, silence=True)
    grade = clip(tmp_path, "ljus", frames + 70, silence=True)
    report = check(tmp_path, source, grade, sourceIn=.4, seconds=1)
    assert report["times"][0] == .4 and report["frames"] == 25
    assert report["meanResidual"] < 1 and report["findings"] == 0
    assert report["audioOffsetMs"] is None


def test_invalid_input_rejected(tmp_path):
    image = tmp_path / "image.png"
    cv.imwrite(str(image), np.zeros((64, 64, 3), np.uint8))
    with pytest.raises(ValueError):
        vision.run("analyze", {"assetId": "a"}, {"a": image}, tmp_path, lambda *_: None)
    with pytest.raises(ValueError):
        vision.run("analyze", {"assetId": "x"}, {}, tmp_path, lambda *_: None)


def test_landmark_displacement_needs_visible_pairs():
    # 3:4 frame. Moving 1/5 of width = 16% of its diagonal.
    source = np.full((33, 4), [.2, .4, .9, .92])
    changed = source.copy()
    changed[[11, 12, 23, 24, 15, 17], 0] += .2
    changed[[19, 21], 2] = .05
    assert vision._joint_change(source, changed, (400, 300)) == {"poseShift": 16., "handShift": 16.}
    changed[[11, 12, 17], 3] = .1
    assert vision._joint_change(source, changed, (400, 300)) == {"handShift": 0.}


def test_motion_adds_references(tmp_path, monkeypatch):
    monkeypatch.setenv("FILMSTUDIO_VISION_MODELS", str(tmp_path))
    monkeypatch.delenv("FILMSTUDIO_YUNET", raising=False)
    grid = np.random.default_rng(42).integers(20, 200, (160, 120, 3), np.uint8)
    frames = np.asarray([np.roll(grid, 4 * i, axis=1) for i in range(50)])
    original = clip(tmp_path, "panorering", frames)
    report = check(tmp_path, original, sourceIn=1 / 24, seconds=1)
    assert report["times"][0] == 1 / 24
    assert len(report["times"]) > 2 and report["motionPx"] > 1
    assert len(report["cuts"]) == 0
    assert report["height"] > report["width"]


def test_reject_modified_weight(tmp_path, monkeypatch):
    wrong = tmp_path / "skadad.onnx"
    wrong.write_bytes(b"synthetic")
    monkeypatch.setenv("FILMSTUDIO_YUNET", str(wrong))
    with pytest.raises(ValueError, match="kontrollsumma"):
        vision.Faces()


def test_suggested_boxes_are_editable_and_clamped():
    from server_validation import SCHEMA
    from jsonschema import Draft202012Validator
    polygon = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/mask"})
    joints = np.zeros((33, 4))
    joints[15], joints[17] = [.98, .5, .99, .98], [1., .49, .99, .94]
    row = dict(time=2.5, faces=[dict(box=[0., .1, .2, .4])], joints=joints.tolist())
    hints = vision._mask_hints(row, (400, 300))
    assert hints["hands"][0]["points"][1][0] == 1
    assert hints["face"][0]["points"][0][0] == 0
    for layer in ("hands", "face"):
        box, = hints[layer]
        assert box.pop("time") == 2.5
        polygon.validate(dict(box, frame=0))


def test_installation_respects_offline(monkeypatch, tmp_path):
    import vision_pose
    import packages
    monkeypatch.setenv("FILMSTUDIO_OFFLINE", "1")
    monkeypatch.setenv("FILMSTUDIO_VISION_MODELS", str(tmp_path))
    monkeypatch.setattr(packages, "download", lambda *_: pytest.fail("unexpected download"))
    with pytest.raises(ValueError, match="offlineläget"):
        vision_pose.ensure_models(install=True)
    with pytest.raises(ValueError, match="Saknas"):
        vision_pose.ensure_models()
    assert not list(tmp_path.iterdir())


def test_yunet_known_face_occlusion(tmp_path):
    """Use only the repository's synthetic reference. Check a known disturbance interval."""
    try:
        vision.Faces()
    except FileNotFoundError:
        pytest.skip("Optional pinned YuNet weights not present")
    file = Path(__file__).resolve().parents[1] / "sample" / "coat-ai.png"
    if not file.is_file():
        pytest.skip("Synthetic sample omitted from this source distribution")
    source = tmp_path / "source.mp4"
    edited = tmp_path / "modified.mp4"
    for dest, effect in [(source, "null"), (edited, "drawbox=x=300:y=85:w=95:h=90:color=black:"
                                                    r"t=fill:enable=between(n\,12\,14)")]:
        launch(["-loop", "1", "-framerate", 25, "-i", file, "-t", 2, "-vf", effect,
                "-c:v", "libx264", "-pix_fmt", "yuv420p", dest])
    report = check(tmp_path, source, edited)
    assert [r["frame"] for r in report["issues"] if r["code"] == "faceMae"] == [12, 13, 14]
    assert report["segments"] == [{"firstFrame": 12, "lastFrame": 15}]
