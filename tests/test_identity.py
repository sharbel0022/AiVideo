"""Source pixel oracles, including bytes at the handoff to the final encoder."""
from contextlib import ExitStack, contextmanager
import cv2 as cv
import numpy as np
import pytest

import render
from server_validation import SHOT
from test_render import box, shot, source, verify


def picture(path, value):
    image = np.full((90, 160, 3), value, np.uint8)
    path.write_bytes(cv.imencode(".png", image)[1].tobytes())
    return image


def test_new_layers_contract_and_priority():
    names = ["face", "hair", "hands", "skin", "foreground_objects", "protect"]
    shapes = [box(0, layer, .1*i, .4, .08, .1) for i, layer in enumerate(names)]
    shapes += [box(0, "person", 0, 0, .8, 1), box(0, "garment", 0, .25, .75, .5),
               box(0, "background", .85, 0, .15, 1)]
    s = shot(masks=shapes, edit={"identityLock": True, "color": "#0000ff", "feather": 0},
             camera="locked", action="", dialogue="", narration="", lighting="", wardrobe="",
             prompt="", background="", referenceIds=[])
    SHOT.validate(s)
    masks = render.mask_frame(s, 1, 200, 80)
    assert set(masks) == {m["layer"] for m in shapes}
    src = np.full((80, 200, 3), 100, np.uint8)
    result = render.compose(src, masks, s["edit"], np.zeros_like(src))
    for i, layer in enumerate(names):
        assert np.all(result[35, 20*i+5] == 100), layer
        assert render.edit_mask(s, 1, 200, 80)[35, 20*i+5] == 0
    assert np.all(result[10, 190] == 0)
    assert np.all(result[10, 165] == 100)  # manual background limits the replacement
    assert result[35, 135, 0] > result[35, 135, 2]


def test_empty_lock_rejected(tmp_path):
    path = tmp_path / "source.png"
    picture(path, 113)
    with pytest.raises(ValueError, match="IDENTITY LOCK"):
        with ExitStack() as stack:
            s = shot(edit={"identityLock": True}, masks=[box(0, "person", 0, 0, 1, 1)])
            render.Scene(stack, s, render.Library({"clip": path}), 160, 90, 25, "contain").frame(0)


def test_locked_encoder_handoff_and_reuse(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "HOME", tmp_path)
    assets = {"clip": tmp_path / "source.png", "overlay": tmp_path / "overlay.png"}
    src = picture(assets["clip"], [49, 114, 55])
    picture(assets["overlay"], [120, 45, 28])
    edit = dict(identityLock=True, fade=.08, transition=.08, brightness=.4, effect="mist",
                overlays=[dict(assetId="overlay", x=0, y=0, width=1, height=1, opacity=1)])
    a = dict(shot(masks=[box(0, "hands", .5, 0, .5, 1)], edit=edit),
             duration=.16, referenceIds=["overlay"])
    b = dict(shot(), id="b", duration=.04, sourceAssetId="overlay")
    project = dict(fps=25, shots=[a, b], captions=[dict(start=0, end=.16, text="HAND HAND")])
    params = dict(project=project, width=160, height=90, fit="contain", burn=True, encoder="libx264")
    raw = []
    real_pipe = render.pipe

    @contextmanager
    def capture(args, **kw):
        with real_pipe(args, **kw) as stream:
            class Recorder:
                def write(self, data):
                    raw.append(np.frombuffer(data, np.uint8).reshape((90, 160, 3)).copy())
                    return stream.write(data)
            yield Recorder() if kw.get("writing") else stream

    monkeypatch.setattr(render, "pipe", capture)
    r = render.run("export", params, assets, tmp_path / "out", lambda *_: None)
    for frame in raw[:4]:
        np.testing.assert_array_equal(frame[:, 80:], src[:, 80:])
    assert raw[2][65:, :80].max() > 225  # subtitle painted outside the protected hand
    assert r["metrics"]["maxProtectedDifference"] == 0
    assert r["metrics"]["protectedPixels"] == 80*90*4
    frames = verify(r["file"], 160, 90, sec=.2)
    assert frames[1, 65:, 85:].max() < 150
    assert frames[1, 65:, :75].max() > 190
    again = render.run("export", params, assets, tmp_path / "out", lambda *_: None)
    assert again["metrics"]["reusedSegments"] == 2


def test_registered_guides_and_overlay(tmp_path):
    files = {key: tmp_path / (key+".png") for key in ("clip", "early", "late", "detail")}
    source_image = picture(files["clip"], 61)
    early = picture(files["early"], [105, 17, 47])
    late = picture(files["late"], [19, 110, 39])
    detail = picture(files["detail"], [3, 5, 251])
    guides = [dict(frame=0, assetId="early"), dict(frame=6, assetId="late")]
    overlays = [dict(assetId="detail", x=.75, y=0, width=.25, height=.25, opacity=1)]
    s = shot(edit=dict(garmentGuides=guides, overlays=overlays, identityLock=True),
             referenceIds=["early", "late", "detail"],
             masks=[box(0, "garment", .1, .2, .8, .7), box(0, "hands", .3, .4, .1, .15)])
    with ExitStack() as stack:
        scene = render.Scene(stack, s, render.Library(files), 160, 90, 25, "contain")
        frames = [scene.frame(i) for i in range(7)]
    np.testing.assert_array_equal(frames[0][65, 110], early[65, 110])
    np.testing.assert_array_equal(frames[-1][65, 110], late[65, 110])
    assert np.all(np.diff([int(f[65, 110, 1]) for f in frames]) > 0)
    for frame in frames:
        np.testing.assert_array_equal(frame[42, 52], source_image[42, 52])
        np.testing.assert_array_equal(frame[8, 147], detail[8, 147])


def test_segment_quality_retry_keeps_best_and_reuses(tmp_path, monkeypatch):
    """Lowering only the test threshold exercises all attempts on real H.264."""
    monkeypatch.setattr(render, "HOME", tmp_path)
    monkeypatch.setattr(render, "LOCKED_LUMA_LIMIT", 0)
    path = tmp_path / "noise.png"
    img = np.random.default_rng(42).integers(0, 256, (90, 160, 3), dtype=np.uint8)
    path.write_bytes(cv.imencode(".png", img)[1].tobytes())
    locked = dict(shot(masks=[box(0, "face", .05, .02, .92, .9)],
                       edit={"identityLock": True}), duration=.12)
    unlocked = dict(shot(), id="b", duration=.04)
    project = dict(fps=25, shots=[locked, unlocked])
    params = dict(project=project, width=160, height=90, fit="contain", encoder="libx264")
    out = tmp_path / "out"
    m = render.run("export", params, {"clip": path}, out, lambda *_: None)["metrics"]
    assert m["segments"] == 2 and m["lockedSegments"] == 1
    assert m["qualityRetries"] == 2
    logs = m["qualityFindings"]
    assert len(logs) == 1 and logs[0]["frames"] == [0, 1, 2]
    assert logs[0]["score"] == min(logs[0]["attempts"])
    verify(out / "film.mp4", 160, 90, sec=.16)
    reuse = render.run("export", params, {"clip": path}, out, lambda *_: None)["metrics"]
    assert reuse["reusedSegments"] == 2 and reuse["qualityRetries"] == 0
    assert reuse["qualityFindings"] == logs


@pytest.mark.parametrize("camera", ["shake", "pan", "zoom", "tilt"])
def test_locked_geometry_matches_clean_video(tmp_path, camera):
    assets = source(tmp_path / "synthetic")
    guarded = shot(camera=camera, masks=[box(0, "face", .1, .1, .8, .8)],
                   edit={"identityLock": True, "effect": "rain", "brightness": .5})
    with ExitStack() as stack:
        media = render.Library(assets)
        clean = render.Scene(stack, shot(camera=camera), media, 160, 180, 25, "cover")
        scene = render.Scene(stack, guarded, media, 160, 180, 25, "cover")
        for i in [2, 4, 8]:
            observed = scene.restore(scene.frame(i))
            np.testing.assert_array_equal(observed[45:135, 40:120], clean.frame(i)[45:135, 40:120])


def test_cuda_oom_fallback_only_for_oom(tmp_path, monkeypatch):
    import engines
    attempts = []

    def synthetic_vace(p, assets, out, progress, w, h, n):
        attempts.append((w, h, n))
        if len(attempts) == 1:
            raise RuntimeError("CUDA error: out of memory")
        return {"metrics": {"width": w, "height": h}}

    monkeypatch.setattr(engines, "H", tmp_path)
    monkeypatch.setattr(engines, "vace", synthetic_vace)
    monkeypatch.setattr(engines, "init", lambda: None)
    monkeypatch.setattr(engines, "models", lambda: [{"id": "B", "installed": True}])
    (tmp_path / "data").mkdir()
    result = engines.run("vace", {}, {}, tmp_path, lambda *_: None)
    assert attempts == [(448, 256, 17), (384, 224, 17)]
    assert result["metrics"]["memoryRetries"] == 1

    def broken(*args):
        raise RuntimeError("Invalid frame shape")

    monkeypatch.setattr(engines, "vace", broken)
    with pytest.raises(RuntimeError, match="Invalid frame"):
        engines.run("vace", {}, {}, tmp_path, lambda *_: None)



def test_optical_flow_retains_manual_correction_both_directions(tmp_path):
    assets = source(tmp_path / "synthetic")
    marks = [box(0, "hands", .24, .25, .12, .23), box(8, "hands", .41, .32, .13, .2),
             box(16, "hands", .29, .38, .08, .15), box(18, "hair", .28, .27, .08, .14)]
    for start, end in [(0, 16), (16, 0)]:
        result = render.run("track", {"shot": shot(masks=marks), "fps": 25, "from": start, "to": end},
                            assets, tmp_path, lambda *_: None)
        assert all(m in result["masks"] for m in marks)
        assert len([m for m in result["masks"] if m["layer"] == "hands" and m["frame"] == 8]) == 1
        assert {m["frame"] for m in result["masks"] if m["layer"] == "hands"} == set(range(17))


def test_edge_matte_reduces_mixed_pixels_but_guards_win():
    source_image = np.full((120, 200, 3), 20, np.uint8)
    source_image[:, :100] = 179
    background = np.full_like(source_image, 47)
    s = shot(masks=[box(0, "person", 0, 0, .495, 1), box(0, "hair", .48, .1, .02, .1)])
    mats = render.mask_frame(s, 0, 200, 120)
    baseline = render.compose(source_image, mats, {"feather": 8}, background)
    changed = render.compose(source_image, mats, {"feather": 8, "identityLock": True}, background)
    expected = np.where(mats["person"][:, :, None] > 0, source_image, background)
    assert np.abs(changed[60].astype(float)-expected[60]).sum() < np.abs(baseline[60].astype(float)-expected[60]).sum()
    assert np.array_equal(changed[mats["hair"]>0], source_image[mats["hair"]>0])


def test_sam_retry_with_smaller_windows(tmp_path, monkeypatch):
    import segment
    sizes = []

    def window(shot, fps, a, b, assets, progress):
        sizes.append(b-a+1)
        if b-a+1 > 9:
            raise MemoryError("cuda")
        return {"masks":[box(i, "face", .4, .4, .13, .13) for i in range(a, b+1)],
                "metrics": {}, "riskFrames": []}

    monkeypatch.setattr(segment, "_track", window)
    marks = [box(7, "face", .4, .4, .13, .13)]
    result = segment.track({"shot":shot(masks=marks), "fps":25, "from":0, "to":24},
                           {}, lambda *_:None)
    assert [25, 17, 9] == sizes[:3]
    assert result["metrics"]["memoryRetries"] == 2
    assert sorted(m["frame"] for m in result["masks"]) == list(range(25))



def test_background_motion_static_fallback_and_depth():
    from render_layers import BackgroundMotion

    rng = np.random.default_rng(108)
    source_image = rng.integers(10, 245, (180, 320, 3), dtype=np.uint8)
    mask = np.zeros((180, 320), np.uint8)
    mask[50:, 50:160] = 255
    plate = np.zeros_like(source_image)
    plate[:, 190:196] = 255
    follow = BackgroundMotion(source_image, mask)
    np.testing.assert_array_equal(follow.apply(source_image, mask, plate), plate)
    np.testing.assert_array_equal(follow.apply(np.zeros_like(plate), mask, plate), plate)
    moved = np.roll(source_image, 12, 1)
    moved[50:, 50:160] = 120
    result = follow.apply(moved, mask, plate)
    x_far = np.where(result[24, :, 0] > 127)[0].mean()
    x_near = np.where(result[172, :, 0] > 127)[0].mean()
    assert abs(x_far - 204.5) <= 1
    assert 0 < x_near - x_far <= 3


def test_follow_camera_scene_static(tmp_path):
    files = {key: tmp_path / (key+".png") for key in ("clip", "back")}
    rng = np.random.default_rng(2)
    for path in files.values():
        img = rng.integers(0, 256, (90, 160, 3), dtype=np.uint8)
        path.write_bytes(cv.imencode(".png", img)[1].tobytes())
    with ExitStack() as stack:
        media = render.Library(files)
        s = shot(masks=[box(0, "person", .3, .2, .4, .67)], edit={"backgroundId": "back"})
        moving = dict(s, edit={"backgroundId": "back", "followCamera": True})
        prior = render.Scene(stack, s, media, 160, 90, 25, "contain")
        changed = render.Scene(stack, moving, media, 160, 90, 25, "contain")
        np.testing.assert_array_equal(prior.frame(1), changed.frame(1))
