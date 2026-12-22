"""All provider calls in this file are synthetic. No external credentials needed."""
import json
from datetime import date
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from astra_intro import director, providers
from server_validation import project_data


@pytest.fixture
def job(tmp_path, monkeypatch):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 22)
    monkeypatch.setattr(providers, "date", FixedDate)
    for key in ("FILMSTUDIO_OFFLINE", "FILMSTUDIO_API", "OPENAI_API_KEY", "CODEX_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(providers, "_cli", lambda: ("codex", "codex-cli 0.177.3", True))
    monkeypatch.setattr(providers.sp, "run", lambda *a, **k: pytest.fail("unexpected process"))
    monkeypatch.setattr(providers, "_request", lambda *a: pytest.fail("unexpected HTTP"))
    sheet = tmp_path / "synthetic.jpg"
    Image.new("RGB", (192, 108), "orange").save(sheet)
    info = dict(width=192, height=108, fps=30, seconds=2, times=[0, 1], file="do-not-forward")
    return (tmp_path, tmp_path / "out",
            dict(provider="offline", assetId="example", projectId="p1",
                 prompt="En scen med orange bakgrund"), sheet, info)


def test_offline_documents(job):
    home, out, params, sheet, info = job
    result = director.direct(*job)
    assert result["provider"] == "offline" and result["reservedUsd"] == 0
    assert project_data(result["project"])["shots"][0]["sourceAssetId"] == params["assetId"]
    assert result["project"]["shots"][0]["duration"] == 2
    for name in ("analysis", "scene_plan", "wardrobe_plan", "lighting_plan", "camera_plan", "quality_plan"):
        assert json.loads((out / (name + ".json")).read_text("utf8"))
    bare = director.direct(home, home / "story", dict(params, assetId=None), None, {})
    assert all(not shot["sourceAssetId"] for shot in bare["project"]["shots"])


@pytest.mark.parametrize("provider", ["codex", "api"])
def test_consent_offline_and_no_fallback(job, monkeypatch, provider):
    job[2]["provider"] = provider
    with pytest.raises(ValueError):
        director.direct(*job)
    job[2].update(approved=True)
    monkeypatch.setenv("FILMSTUDIO_OFFLINE", "1")
    assert not director.status()["codex"] and not director.status()["api"]
    with pytest.raises(ValueError):
        director.direct(*job)


def test_codex_contract_and_cache(job, monkeypatch):
    plan = director.direct(*job)["plan"]
    job[2].update(provider="codex", approved=True, review=True)
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    monkeypatch.setenv("CODEX_API_KEY", "mock")

    def fake(args, cwd, input, env, **kwargs):
        assert "--ephemeral" in args and "read-only" in args and "--ignore-user-config" in args
        assert "--image" in args and b"do-not-forward" not in input and b"quality" in input
        assert job[2]["prompt"] not in args and args[-1] == "-"
        assert not any(key in env for key in ("OPENAI_API_KEY", "CODEX_API_KEY"))
        assert set(p.name for p in cwd.iterdir()) == {"sheet.jpg", "schema.json"}
        assert (cwd / "sheet.jpg").read_bytes() == job[3].read_bytes()
        (cwd / "result.json").write_text(json.dumps(plan))
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(providers.sp, "run", fake)
    result = director.direct(*job)
    assert not result["cached"] and result["plan"] == plan
    monkeypatch.setattr(providers.sp, "run", lambda *a, **kw: pytest.fail("cache miss"))
    cached = director.direct(job[0], job[0] / "second", *job[2:])
    assert cached["cached"] and cached["plan"] == plan


def test_invalid_response_not_cached(job, monkeypatch):
    plan = director.direct(*job)["plan"]
    plan["scenes"][0]["duration"] = 20
    job[2].update(provider="codex", approved=True)
    def invalid(args, cwd, **kw):
        (cwd / "result.json").write_text(json.dumps(plan))
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(providers.sp, "run", invalid)
    with pytest.raises(ValueError):
        director.direct(*job)
    with pytest.raises(ValueError, match="redan"):
        director.direct(*job)


def enable_api(monkeypatch, calls="1", budget="2"):
    for key, value in dict(FILMSTUDIO_API="1", OPENAI_API_KEY="mock", FILMSTUDIO_MAX_CALLS=calls,
                           FILMSTUDIO_PROJECT_USD=budget, FILMSTUDIO_PRICE_ACCEPTED="2026-12-22").items():
        monkeypatch.setenv(key, value)


def test_api_budget_consent_ceiling_and_cache(job, monkeypatch):
    plan = director.direct(*job)["plan"]
    job[2].update(provider="api", approved=True, maxUsd=0.1)
    assert not director.status()["api"]
    with pytest.raises(ValueError):
        director.direct(*job)
    enable_api(monkeypatch)
    with pytest.raises(ValueError):
        director.direct(*job)
    job[2]["maxUsd"] = 1
    calls = []

    def fake(body):
        calls.append(body)
        assert not body["store"] and not body.get("tools")
        assert body["text"]["format"]["strict"] and body["max_output_tokens"] <= 8000
        assert body["input"][0]["content"][1]["image_url"].startswith("data:image/jpeg;base64,")
        return {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(plan)}]}]}
    monkeypatch.setattr(providers, "_request", fake)
    assert director.direct(*job)["reservedUsd"] == 1
    assert director.direct(job[0], job[0] / "cached", *job[2:])["cached"]
    job[2]["prompt"] += " test"
    with pytest.raises(ValueError, match="budget"):
        director.direct(job[0], job[0] / "other", *job[2:])
    assert len(calls) == 1


def test_api_unknown_charge_keeps_reservation(job, monkeypatch):
    enable_api(monkeypatch, calls="10", budget="1")
    job[2].update(provider="api", approved=True, maxUsd=1)
    def failed(*args):
        raise TimeoutError
    monkeypatch.setattr(providers, "_request", failed)
    with pytest.raises(ValueError):
        director.direct(*job)
    with pytest.raises(ValueError, match="budget"):
        director.direct(job[0], job[0] / "new", *job[2:])


def test_codex_image_requires_verified_selftest(job, monkeypatch):
    home, out, params, *_ = job
    monkeypatch.setenv("CODEX_HOME", str(home))
    params.update(approved=True)
    assert not director.status(home)["imageGeneration"]
    with pytest.raises(ValueError):
        director.codex_image(home, out, params)
    thread = "11223344-2233-4455-6677-889911223344"

    def image_task(args, cwd, input, **kwargs):
        assert "--json" in args and b"red" in input and "--image" not in args
        folder = home / "generated_images" / thread
        folder.mkdir(parents=True)
        im = Image.new("RGB", (512, 512), "white")
        ImageDraw.Draw(im).ellipse((96, 96, 416, 416), fill="red")
        im.save(folder / "ig_synthetic.png")
        return subprocess.CompletedProcess(args, 0, stdout=(
            json.dumps(dict(type="thread.started", thread_id=thread)) + "\n"
            '{"type":"item.completed","item":{"type":"agent_message","text":"ok"}}\n'
            '{"type":"turn.completed"}\n').encode())
    monkeypatch.setattr(providers.sp, "run", image_task)
    test = director.codex_image(home, out, dict(approved=True, selfTest=True))
    assert Path(test["file"]).is_file() and director.status(home)["imageGeneration"]


def test_digest_and_offset(job):
    job[4].update(times=[10.5, 11.5])
    result = director.direct(*job)
    assert result["project"]["shots"][0]["sourceIn"] == 10.5
    job[2].update(provider="codex", approved=True)
    with pytest.raises(ValueError, match="ändrats"):
        director.direct(*job, expected_digest="0" * 64)


def test_api_expired_or_missing_price(job, monkeypatch):
    enable_api(monkeypatch)
    monkeypatch.delenv("FILMSTUDIO_PRICE_ACCEPTED")
    assert not director.status()["api"]
    monkeypatch.setattr(providers, "PRICE_DATE", "2026-10-01")
    monkeypatch.setenv("FILMSTUDIO_PRICE_ACCEPTED", "2026-10-01")
    assert not director.status()["api"]


def test_reject_unrelated_generated_files(job, monkeypatch):
    home = job[0]
    monkeypatch.setenv("CODEX_HOME", str(home))
    folder = home / "generated_images" / "another"
    folder.mkdir(parents=True)
    Image.new("RGB", (192, 192), "red").save(folder / "ig_unrelated.png")
    events = (b'{"type":"thread.started","thread_id":"11223344-2233-4455-6677-889911223344"}\n'
              b'{"type":"turn.completed"}\n')
    with pytest.raises(ValueError, match="entydig"):
        providers._generated_file(events, 0)
    with pytest.raises(ValueError):
        providers._generated_file(events.replace(b"turn.completed", b"turn.failed"), 0)


def test_optional_image_model(job, monkeypatch):
    import base64
    from io import BytesIO
    from astra_intro import intro

    home, out, params, sheet, info = job
    (home / "plan.json").write_text(json.dumps(dict(hero=0, wardrobe="test", background="test")))
    (home / "shot0.jpg").write_bytes(sheet.read_bytes())

    def send(request, timeout):
        data = json.loads(request.data)
        assert data["tools"] == [{"type": "image_generation", "model": "gpt-image-2.5-flare", "action": "edit"}]
        assert data["max_tool_calls"] == 1
        png = base64.b64encode(b"\x89PNG\r\n\x1a\nmock").decode()
        return BytesIO(json.dumps({"output": [{"type": "image_generation_call", "result": png}]}).encode())
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    monkeypatch.setattr(intro.urllib.request, "urlopen", send)
    intro.concept(home, fast=True)
    assert (home / "concept.png").is_file()
