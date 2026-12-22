"""Private-by-default director and analysis, using a local synthetic film only."""
from test_server import local, clip, wait_job
from db import StudioDB


def test_recovery_keeps_external_jobs_stopped(tmp_path):
    db = StudioDB(tmp_path)
    db.migrate()
    one = db.submit("direct", {"provider": "api"})
    db.claim()
    two = db.submit("codex_image", {"selfTest": True})
    three = db.submit("direct", {"provider": "offline"})
    db.recover()
    assert db.lookup(one["id"])["status"] == db.lookup(two["id"])["status"] == "cancelled"
    assert db.claim()["id"] == three["id"]


def test_private_pipeline(local, tmp_path, monkeypatch):
    client, headers, home, app = local
    monkeypatch.setenv("FILMSTUDIO_OFFLINE", "1")
    assert client.get("/api/director").json()["codex"] is False
    source = clip(tmp_path)
    result = client.post("/api/assets", files={"file": ("sample.mp4", source.read_bytes())}, headers=headers)
    assert result.status_code == 200
    aid = result.json()["id"]
    task = next(j for j in client.get("/api/state").json()["jobs"] if j["kind"] == "analyze")
    done = wait_job(client, task["id"], {"failed", "done"})
    assert done["status"] == "done", done["message"]
    jid = task["id"]
    response = client.get("/api/director/transfer/" + jid)
    assert set(response.json()) == {"times", "seconds", "width", "height", "fps", "sourceIn"}
    assert client.get(f"/api/artifacts/{jid}/sheet.jpg").content.startswith(b"\xff\xd8")
    assert client.get(f"/api/artifacts/{jid}/private.txt").status_code == 404

    def send(kind="direct", **params):
        return client.post("/api/jobs", json=dict(kind=kind, params=params), headers=headers)

    request = dict(assetId=aid, analysisId=jid, projectId="demo", prompt="Första dagen")
    assert send(**request, provider="codex", approved=False).status_code == 422
    assert send(**request, provider="codex", approved=True).status_code == 422
    assert send(**request, provider="api", approved=True).status_code == 422
    assert send("codex_image", approved=True, selfTest=True).status_code == 422
    assert send(**request, provider="offline", approved=False, review=True).status_code == 422
    other = dict(request, assetId=done["result"]["assetId"])
    assert send(**other, provider="offline", approved=False).status_code == 422
    ok = send(**request, provider="offline", approved=False)
    assert ok.status_code == 200, ok.text
    plan = wait_job(client, ok.json()["id"], {"failed", "done"})
    assert plan["status"] == "done", plan["message"]
    assert plan["result"]["project"]["shots"][0]["sourceAssetId"] == aid
    for name in ("analysis", "scene_plan", "wardrobe_plan", "lighting_plan", "camera_plan", "quality_plan"):
        assert client.get(f"/api/artifacts/{plan['id']}/{name}.json").status_code == 200
    check = send("inspect", assetId=aid, referenceId=aid, seconds=1)
    qc = wait_job(client, check.json()["id"], {"failed", "done"})
    assert qc["status"] == "done", qc["message"]
    assert client.get(f"/api/artifacts/{qc['id']}/comparison.mp4").status_code == 200
    (home / "exports" / jid / "sheet.jpg").write_bytes(b"changed")
    assert send(**request, provider="offline", approved=False).status_code == 422
