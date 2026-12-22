"""Synthetic-only integration checks. Isolated HOME, SQLite and local subprocesses."""
import gzip
import io
import json
import shutil
import sqlite3
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import db
from server import BASE, HOME, create_app
from server_media import tool
from server_validation import project_data

URL = "http://127.0.0.1:23341"


def shot(sid="shot", source=None):
    return dict(id=sid,duration=1,sourceType="video" if source else "text",sourceAssetId=source,
                sourceIn=0,action="Gå",dialogue="",narration="Hej",wardrobe="",background="",
                camera="zoom",lighting="",prompt="A forest",referenceIds=[],seed=41)


def project(source=None):
    return dict(version=1,projectId="stad",title="Staden",language="sv",aspectRatio="16:9",
                fps=25,characters=["Nora"],locations=["Torget"],style="Drama",shots=[shot(source=source)])


def still():
    file = io.BytesIO()
    Image.new("RGB",(240,180),(10,60,130)).save(file, format="PNG")
    return file.getvalue()


def ff(*args):
    return subprocess.run([tool(HOME, "ffmpeg"),"-v","error","-nostdin",*map(str,args)],
                          check=True,stdout=subprocess.PIPE,timeout=60).stdout


def clip(folder, *, rotated=False):
    target = folder / "test.mp4"
    source = folder / "video.mp4" if rotated else target
    ff("-f","lavfi","-i","testsrc2=s=320x180:r=25:d=2",
       "-vf","select=if(lt(n\\,25)\\,1\\,not(mod(n\\,2)))","-fps_mode","vfr",
       "-an","-c:v","libx264","-pix_fmt","yuv420p",source)
    if rotated:
        ff("-display_rotation:v:0","90","-i",source,"-codec","copy",target)
    return target


def session(client):
    res = client.get("/api/state")
    assert res.status_code == 200
    return {"X-Session":res.json()["token"],"Origin":URL}


@pytest.fixture
def local(tmp_path):
    home = tmp_path / "Lokal studio Åäö"
    # The source tree can be read-only and separate from the installed binaries.
    # Give the isolated worker the same verified executables as the live server.
    from test_server_live import copy_tools
    copy_tools(home)
    app = create_app(home)
    with TestClient(app, base_url=URL) as c:
        yield c, session(c), home, app


def test_access_and_lifecycle(local):
    c, h, home, app = local
    assert c.get("/health").json()["ok"]
    assert c.get("/api/state",headers={"Host":"localhost.example"}).status_code == 403
    external = {"Sec-Fetch-Site":"cross-site", "Sec-Fetch-Mode":"navigate","Sec-Fetch-Dest":"document"}
    assert c.get("/api/state", headers=external).status_code == 403
    (home/"reports"/"latest.html").write_text("<p>Test</p>",encoding="utf-8")
    assert c.get("/reports/latest.html", headers=external).status_code == 200
    assert c.post("/api/projects",json=project()).status_code == 403
    assert c.post("/api/projects",json=project(),headers={**h,"Origin":"http://127.0.0.1:34333"}).status_code == 403
    assert c.post("/api/settings",json={"name":"Min biograf"},headers=h).json()["name"] == "Min biograf"
    assert c.post("/api/projects",json=project(),headers=h).json() == project()
    p = project()
    p["shots"] += [shot("s2"),shot("s3")]
    p["shots"][2]["locked"] = True
    p["shots"][1]["action"] = "Ett steg framåt"
    p["shots"].reverse()
    assert c.post("/api/projects",json=p,headers=h).json() == p
    assert c.post("/api/projects",json=p,headers=h).json() == p
    v = c.get("/api/projects/stad/versions").json()
    assert [r["revision"] for r in v] == [2,1]
    assert c.get("/api/projects/stad/versions/1").json() == project()
    assert c.post("/api/jobs",json={"kind":"story","params":{"project":p,"shotId":"s3","language":"sv",
             "duration":4,"text":"Regenerera låst scen"}},headers=h).status_code == 422
    imported = c.post("/api/import",json={**project("bild"),"_assets":[{"id":"bild","file":"bild.jpg"}]},headers=h)
    assert imported.status_code == 200, imported.text
    result = imported.json()
    assert result["projectId"] != p["projectId"] and result["missingAssets"] == ["bild"]
    assert "_assets" not in result
    assert c.get("/api/state").json()["projects"][1] == p
    assert c.get("/api/schema").json()["properties"]["version"]["const"] == 1
    assert c.post("/api/stop",headers=h,json={}).status_code == 409


def test_json_validation():
    for k,v in (("version",2),("language","foo"),("fps",101),("shots",[shot(),shot()]),
                ("shots",[dict(shot(),duration=-1)]),("shots",[dict(shot(),sourceAssetId="../../tmp")]),
                ("shots",[dict(shot(),duration=float("nan"))]),("shots",[dict(shot(),duration=9999),
                dict(shot("s2"),duration=9999)]),("shots",[dict(shot(),workflow={})]),
                ("captions",[{"text":"fel","start":4,"end":2}]),("projectId","bad\n")):
        with pytest.raises(ValueError):
            project_data({**project(),k:v})
    p = project()
    del p["shots"][0]["seed"]
    with pytest.raises(ValueError,match="seed"):
        project_data(p)


def test_ingest_and_permissions(local):
    c,h,home,app = local
    raw = still()
    for name in ("../hej.png","film.mp4","hej.mp3","hej.exe","bad.jpg"):
        response=c.post("/api/assets",headers=h,files={"file":(name,raw)})
        assert response.status_code == 422, response.text
    assert not list((home/"data/media").glob("*"))
    asset = c.post("/api/assets",headers=h,files={"file":("Färger åäö.png",raw)}).json()
    assert asset["kind"] == "image" and asset["width"] == 240
    assert c.get(asset["thumb"]).content.startswith(b"\xff\xd8")
    assert c.get(asset["url"]).content == raw
    assert c.get(f"/api/assets/{asset['id']}/download").content == raw
    assert c.post("/api/open-folder",headers=h,json={"path":"x"}).status_code == 422
    assert c.post("/api/jobs",headers=h,json={"kind":"run","params":{}}).status_code == 422
    assert c.post("/api/jobs",headers=h,json={"kind":"asr","params":{"assetId":"missing"}}).status_code == 422
    for folder in ("models","cache/inference","cache/segments","cache/render","exports/session","cache/other"):
        d = home/folder
        d.mkdir(exist_ok=True,parents=True)
        (d/"t").write_bytes(b"test")
    assert c.post("/api/cache/clear",headers=h,json={}).json() == {"removedBytes":12,"cacheBytes":0}
    assert (home/"models/t").is_file() and (home/"cache/other/t").is_file()
    assert (home/"exports/session/t").is_file() and c.get(asset["url"]).content == raw
    p = project(asset["id"])
    p["shots"][0]["sourceType"] = "image"
    assert c.post("/api/projects",json=p,headers=h).json() == p
    # Simulate an unavailable drive on a disposable file only.
    file = home / app.state.db.asset(asset["id"])["path"]
    file.rename(file.with_suffix(".offline"))
    snapshot = c.get("/api/state").json()
    assert not snapshot["assets"] and snapshot["projects"][0]["missingAssets"] == [asset["id"]]


def wait_job(c, jid, accepted, timeout=60):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        job = c.get("/api/jobs/" + jid).json()
        if job["status"] in accepted:
            return job
        time.sleep(.15)
    raise AssertionError(job)


def test_rotated_vfr_and_export(local,tmp_path):
    c,h,home,app = local
    path = clip(tmp_path,rotated=True)
    raw = path.read_bytes()
    response = c.post("/api/assets",headers=h,files={"file":("Mobil å.mp4",raw)})
    assert response.status_code == 200, response.text
    a = response.json()
    assert a["height"] == 320 and a["width"] == 180 and a["rotation"] in (90,270)
    assert a["vfr"] and not a["hasAudio"] and len(a["warnings"]) >= 2
    assert c.get(a["url"],headers={"Range":"bytes=0-31"}).status_code == 206
    timing = json.loads(gzip.decompress(c.get(f"/api/assets/{a['id']}/timing").content))
    assert 32 <= len(timing["presentationTimestamps"]) <= 40
    assert c.get(f"/api/assets/{a['id']}/download").content == path.read_bytes() == raw
    p = project(a["id"])
    p["shots"][0].update(masks=[{"frame":0,"type":"box","layer":"garment",
                                "points":[[.2,.3],[.7,.8]],"radius":.03}],
                          edit={"color":"#0033aa","margin":1,"feather":3})
    args = {"kind":"export","params":{"project":p,"width":180,"height":320,"fit":"contain","burn":True}}
    response = c.post("/api/jobs",headers=h,json=args)
    assert response.status_code == 200, response.text
    jid = response.json()["id"]
    wait_job(c,jid,["running"])
    assert c.post(f"/api/jobs/{jid}/cancel",headers=h,json={}).status_code == 200
    wait_job(c,jid,["cancelled"])
    assert c.post(f"/api/jobs/{jid}/resume",headers=h,json={}).status_code == 200
    result = wait_job(c,jid,["done","failed"])
    assert result["status"] == "done", result
    data = result["result"]
    assert data["metrics"]["frames"] == 25 and data["metrics"]["wallSeconds"] > 0
    file = c.get(f"/api/assets/{data['assetId']}/download")
    assert file.content[4:8] == b"ftyp" and len(file.content) == data["size"]
    exported = tmp_path/"export.mp4"
    exported.write_bytes(file.content)
    ff("-xerror","-i",exported,"-f","null","-")


def test_migration_queue_and_recovery(tmp_path):
    store = db.StudioDB(tmp_path)
    store.migrate()
    store.migrate()
    first = store.submit("tts",{"text":"ett"})["id"]
    second = store.submit("tts",{"text":"två"})["id"]
    store.change(second,"up")
    assert store.claim()["id"] == second
    with pytest.raises(sqlite3.IntegrityError):
        store.claim()
    store.recover()
    assert store.claim()["id"] == second
    store.change(second,"cancel")
    store.recover()
    assert store.lookup(second)["status"] == "cancelled"
    assert store.claim()["id"] == first
    with store.connect() as con:
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        plan = con.execute("EXPLAIN QUERY PLAN SELECT id FROM jobs WHERE status='queued' ORDER BY priority,created LIMIT 1")
        assert "jobs_next" in str([tuple(row) for row in plan])
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_reopen_demo(tmp_path):
    home = tmp_path / "Studio"
    demo = home/"exports"/"demo"
    demo.mkdir(parents=True)
    p = project("still")
    p["shots"][0]["sourceType"] = "image"
    (demo/"still.png").write_bytes(still())
    manifest = dict(p,_assets=[dict(id="still",file="still.png",kind="image",name="Färg")])
    (demo/"project.json").write_text(json.dumps(manifest),encoding="utf-8")
    with TestClient(create_app(home), base_url=URL) as c:
        h = session(c)
        assert c.get("/api/state").json()["projects"] == [p]
        p["title"] = "Ändrad"
        assert c.post("/api/projects",headers=h,json=p).status_code == 200
    with TestClient(create_app(home), base_url=URL) as c:
        data = c.get("/api/state").json()
        assert data["projects"] == [p] and len(data["assets"]) == 1
        assert data["token"] != h["X-Session"]



def test_astra_example():
    src = (BASE/"docs/ASTRA.md").read_text(encoding="utf-8")
    value = json.loads(src.split(chr(96)*3 + "json")[1].split(chr(96)*3)[0])
    assert project_data(value) == value
    assert sum(shot["duration"] for shot in value["shots"]) == 12


@pytest.mark.parametrize("ext", [".webm",".mov",".wav",".mp3",".jpeg",".webp"])
def test_other_media(local,tmp_path,ext):
    c,h,home,app = local
    src = tmp_path/("sample"+ext)
    if ext in (".webm", ".mov"):
        ff("-f","lavfi","-i","testsrc2=s=160x90:r=25:d=0.4","-f","lavfi","-i",
           "sine=frequency=440:duration=0.4","-c:v","libvpx-vp9" if ext == ".webm" else "libx264",
           "-c:a","libopus" if ext == ".webm" else "aac", src)
        expected = "video"
    elif ext in (".wav", ".mp3"):
        ff("-f","lavfi","-i","sine=frequency=440:duration=0.4",src)
        expected = "audio"
    else:
        Image.new("RGB",(200,100),(240,40,90)).save(src)
        expected = "image"
    raw = src.read_bytes()
    response = c.post("/api/assets",headers=h,files={"file":(src.name,raw)})
    assert response.status_code == 200,response.text
    data = response.json()
    assert data["kind"] == expected
    assert data["hasAudio"] == (expected != "image")
    assert c.get(data["url"]).content
    assert c.get(f"/api/assets/{data['id']}/download").content == raw
