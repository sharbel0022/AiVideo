"""Real loopback integration with the synthetic showcase, never personal projects."""
from contextlib import contextmanager
import json
import shutil
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn

from server import create_app, HOME
from server_media import safe_file, safe_name, tool


@contextmanager
def local_server(home):
    app = create_app(home)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        cfg = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error",
                             access_log=False, proxy_headers=False, ws="none")
        server = uvicorn.Server(cfg)
        app.state.server = server
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        started = time.monotonic()
        thread.start()
        try:
            while not server.started and thread.is_alive() and time.monotonic() - started < 60:
                time.sleep(.025)
            assert server.started and thread.is_alive()
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=20) as c:
                r = c.get("/health")
                assert r.status_code == 200 and r.json()["worker"]
                yield c, round(time.monotonic()-started, 3)
            thread.join(12)
            assert not thread.is_alive() and not app.state.queue.thread.is_alive()
        finally:
            server.should_exit = True
            thread.join(15)


def copy_tools(home):
    tools = home / "tools"
    tools.mkdir(parents=True)
    for name in ("ffmpeg", "ffprobe"):
        source = Path(tool(HOME, name))
        target = tools / source.name
        try:
            target.hardlink_to(source)
        except OSError:
            shutil.copyfile(source, target)
        assert Path(tool(home, name)) == target


def test_loopback_demo_stop_reopen(tmp_path, record_property):
    source = HOME / "exports" / "demo"
    if not (source / "project.json").is_file():
        pytest.skip("Kör först demot för att kontrollera registrering av filmen.")
    home = tmp_path / "Åäö lokal"
    copy_tools(home)
    root = home / "exports" / "demo"
    root.mkdir(parents=True)
    doc = json.loads((source / "project.json").read_text(encoding="utf-8-sig"))
    assert doc["projectId"] == "nyckeln-till-slottet"
    for item in doc["_assets"]:
        media = safe_file(source, safe_name(item["file"]))
        shutil.copyfile(media, root / media.name)
    (root / "project.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    with local_server(home) as (c, cold):
        record_property("coldSeconds", cold)
        response = c.get("/api/state")
        assert response.status_code == 200
        state = response.json()
        assert state["demoError"] is None
        assert len(state["assets"]) == len(doc["_assets"]) > 0
        record_property("demoAssets", len(state["assets"]))
        assert len(state["projects"]) == 1
        project = state["projects"][0]
        assert len(project["shots"]) == 3 and sum(s["duration"] for s in project["shots"]) == 12
        record_property("demoShots", len(project["shots"]))
        record_property("demoDurationSeconds", sum(s["duration"] for s in project["shots"]))
        assert not project.get("missingAssets")
        for a in state["assets"]:
            result = c.get(a["url"], headers={"Range":"bytes=0-63"})
            assert result.status_code == 206 and len(result.content) == 64
            if a["thumb"]:
                assert c.get(a["thumb"]).content[:2] == b"\xff\xd8"
        assert c.get("/api/assets/demoMovie/download").content == (root/"movie.mp4").read_bytes()
        session = {"X-Session": state["token"]}
        project["title"] += " · prov"
        assert c.post("/api/projects", headers=session, json=project).json() == project
        assert c.post("/api/stop", json={}).status_code == 403
        assert c.get("/api/health").json()["ok"]
        assert c.post("/api/stop", headers=session, json={}).json()["ok"]
    with local_server(home) as (c, warm):
        record_property("warmSeconds", warm)
        restored = c.get("/api/state").json()
        assert restored["projects"] == [project] and len(restored["assets"]) == len(doc["_assets"])
        assert c.post("/api/stop", headers=session, json={}).status_code == 403
        assert c.post("/api/stop", headers={"X-Session": restored["token"]}, json={}).status_code == 200


def test_shutdown_while_job_running(tmp_path, record_property):
    from PIL import Image
    from io import BytesIO
    from test_server import project, wait_job
    home = tmp_path / "aktiva"
    copy_tools(home)
    f = BytesIO()
    Image.new("RGB", (192,108), "steelblue").save(f, "PNG")
    with local_server(home) as (c, _):
        session = {"X-Session": c.get("/api/state").json()["token"]}
        upload = c.post("/api/assets", headers=session, files={"file":("Källa.png",f.getvalue())})
        assert upload.status_code == 200
        payload = project(upload.json()["id"])
        payload["shots"][0].update(sourceType="image", duration=2)
        args = {"kind":"export","params":{"project":payload,"width":320,"height":180,"fit":"contain","burn":True}}
        job = c.post("/api/jobs", headers=session, json=args).json()
        wait_job(c, job["id"], ["running"])
        assert c.post("/api/stop", headers=session, json={}).status_code == 200
    with local_server(home) as (c, _):
        session = {"X-Session": c.get("/api/state").json()["token"]}
        job = wait_job(c,job["id"],["done","failed"],timeout=90)
        assert job["status"] == "done", job["message"]
        metrics = job["result"]["metrics"]
        assert metrics["frames"] == 50 and metrics["duration"] == 2
        for key in ("wallSeconds", "encoder", "frames", "systemPeakVRAM", "workerPeakRSS"):
            record_property(key, metrics[key])
        response = c.get('/api/assets/'+job["result"]["assetId"]+'/download')
        assert response.content[4:8] == b"ftyp"
        assert c.post("/api/stop",headers=session,json={}).status_code == 200



def test_swedish_voice_and_asr_http(tmp_path, record_property):
    """Run installed local speech models from a separate test HOME, not from user data."""
    import re
    from test_server import wait_job
    from packages import FILES, source
    from voices import NARR
    inventory = HOME / "reports" / "files.json"
    if not inventory.is_file():
        pytest.skip("Verifierade lokala modellfiler behövs för röstprovet.")
    tested = json.loads(inventory.read_text(encoding="utf-8-sig"))
    media = [entry for entry in FILES if entry["group"] in ("E1", "E2")]
    if not media or not all(tested.get(e["target"],{}).get("verified") and source(e).is_file()
                            and source(e).stat().st_mtime_ns == tested[e["target"]].get("mtime")
                            for e in media):
        pytest.skip("Svensk röst eller Whisper är inte installerad och verifierad.")
    home = tmp_path / "röst"
    copy_tools(home)
    (home / "reports").mkdir()
    records = {}
    for entry in media:
        target = home / "models" / entry["target"]
        target.parent.mkdir(exist_ok=True,parents=True)
        try:
            target.hardlink_to(source(entry))
        except OSError:
            shutil.copy2(source(entry), target)
        assert target.stat().st_size == entry["size"]
        records[entry["target"]] = tested[entry["target"]]
    (home/"reports"/"files.json").write_text(json.dumps(records), encoding="utf-8")
    with local_server(home) as (c, _):
        session = {"X-Session": c.get("/api/state").json()["token"]}
        tts = c.post("/api/jobs", headers=session, json={"kind":"tts","params":{"text":NARR}}).json()
        speech = wait_job(c, tts["id"], ["done","failed"], timeout=90)
        assert speech["status"] == "done", speech["message"]
        key = speech["result"]["assetId"]
        wav = c.get("/api/assets/"+key+"/download").content
        assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE" and len(wav)>20000
        record_property("ttsSeconds", speech["result"]["metrics"]["wallSeconds"])
        asr = c.post("/api/jobs", headers=session, json={"kind":"asr","params":{"assetId":key}}).json()
        spoken = wait_job(c, asr["id"], ["done","failed"], timeout=90)
        assert spoken["status"] == "done", spoken["message"]
        record_property("asrSeconds", spoken["result"]["metrics"]["wallSeconds"])
        seg = spoken["result"]["segments"]
        assert seg and all(0 <= s["start"] < s["end"] and s["text"].strip() for s in seg)
        record_property("segments", len(seg))
        # Word-level error rate on the public synthetic narration. A technical
        # integration pass alone does not mean every word was recognized.
        expected = re.findall(r"\w+",NARR.lower())
        recognized = re.findall(r"\w+",spoken["result"]["text"].lower())
        dp = list(range(len(recognized)+1))
        for i, word in enumerate(expected, 1):
            row = [i]
            for j, guess in enumerate(recognized, 1):
                row.append(min(row[-1]+1, dp[j]+1, dp[j-1]+int(guess!=word)))
            dp = row
        record_property("wordErrors", dp[-1])
        record_property("referenceWordCount", len(expected))
        record_property("wordErrorRate", round(dp[-1]/len(expected),4))
        assert c.post("/api/stop", headers=session, json={}).status_code == 200
