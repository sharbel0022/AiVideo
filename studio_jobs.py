"""Queue boundary for local analysis and explicitly reviewed director requests."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import psutil

from server_media import safe_file

FILES = {"analyze": {"analysis.json", "sheet.jpg", "measurements.jsonl"},
         "inspect": {"analysis.json", "sheet.jpg", "comparison.mp4", "measurements.jsonl"},
         "direct": {"analysis.json", "scene_plan.json", "wardrobe_plan.json",
                    "lighting_plan.json", "camera_plan.json", "quality_plan.json"}}
FIELDS = ("width", "height", "fps", "seconds", "times", "sourceIn")


def hardware_load():
    ram = psutil.virtual_memory()
    data = dict(ramUsed=ram.total - ram.available, ramTotal=ram.total, vramUsed=None, vramTotal=None)
    try:
        import pynvml as nv
        nv.nvmlInit()
        try:
            mem = nv.nvmlDeviceGetMemoryInfo(nv.nvmlDeviceGetHandleByIndex(0))
            data.update(vramUsed=mem.used, vramTotal=mem.total)
        finally:
            nv.nvmlShutdown()
    except Exception:
        pass  # CPU-only operation, or unavailable driver.
    return data


def director_status(home):
    try:
        from astra_intro.director import status
        return status(home)
    except Exception:
        return dict(model="gpt-6.3-astra", offline=True, codex=False, chatgpt=False,
                    api=False, imageGeneration=False, cliVersion="")


def artifact(db, home, jid, name):
    if not re.fullmatch("[a-f0-9]{32}", jid):
        raise KeyError(jid)
    task = db.lookup(jid)
    if task["status"] != "done" or name not in FILES.get(task["kind"], ()):
        raise KeyError(name)
    root = home / "exports" / jid
    path = safe_file(home, str(Path("exports") / jid / name))
    if path != root / name:
        raise KeyError(name)
    return path


def transfer(db, home, jid, aid=None):
    image = artifact(db, home, jid, "sheet.jpg")
    task = db.lookup(jid)
    if aid is not None and task["params"]["assetId"] != aid:
        raise ValueError("Kontaktkartan tillhör en annan video.")
    result = task["result"]
    with image.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != result.get("sheetDigest"):
            raise ValueError("Kontaktkartan har ändrats. Analysera klippet igen.")
    return {k: result["analysis"][k] for k in FIELDS}, image


def prepare_transfer(db, home, kind, params):
    if kind not in {"direct", "codex_image"}:
        return
    if params.get("provider") != "offline" and os.getenv("FILMSTUDIO_OFFLINE") == "1":
        raise ValueError("Extern regi är avstängd i offlineläget.")
    if params.get("analysisId"):
        transfer(db, home, params["analysisId"], params["assetId"])
        if (db.lookup(params["analysisId"])["kind"] == "inspect") != bool(params.get("review")):
            raise ValueError("Välj en jämförelse för granskning eller en källanalys för regi.")
    elif params.get("review"):
        raise ValueError("Välj en kontaktkarta för visuell granskning.")


def process(db, home, job, out):
    kind, params = job["kind"], job["params"]

    def progress(p, text="Arbetar"):
        db.progress(job["id"], p, text)

    if kind in {"analyze", "inspect"}:
        import vision
        paths = db.asset_paths()
        assets = {params[k]: safe_file(home, paths[params[k]])
                  for k in ("assetId", "referenceId") if k in params}
        result = vision.run(kind, params, assets, out, progress)
        with (out / "sheet.jpg").open("rb") as stream:
            result["sheetDigest"] = hashlib.file_digest(stream, "sha256").hexdigest()
    else:
        from astra_intro.director import codex_image, direct
        prepare_transfer(db, home, kind, params)
        progress(.08, "Förbereder regi")
        if kind == "codex_image":
            result = codex_image(home, out, params)
        else:
            meta, image = ({}, None)
            if params.get("analysisId"):
                meta, image = transfer(db, home, params["analysisId"], params["assetId"])
            digest = db.lookup(params["analysisId"])["result"]["sheetDigest"] if image else None
            result = direct(home, out, params, image, meta, expected_digest=digest)
    if "file" in result:
        result["file"] = str(result["file"])
    return result
