"""Short-lived process. The parent owns the queue and final SQLite commit."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

from db import StudioDB, encode
from server_media import safe_file


def perform(home, job_id):
    db = StudioDB(home)
    job = db.lookup(job_id)
    if job["status"] != "running":
        raise RuntimeError("Jobbet är inte aktivt.")
    out = home / "exports" / job_id
    out.mkdir(exist_ok=True, parents=True)
    if out.resolve() != out:
        raise ValueError("Felaktig målmapp.")
    kind = job["kind"]
    if kind in {"direct", "codex_image", "analyze", "inspect"}:
        from studio_jobs import process
        return process(db, home, job, out)
    if kind in {"preview", "export", "track"}:
        from render import run
    else:
        from engines import run
    paths = db.asset_paths()
    params = job["params"]
    # Pass only assets linked to this job. An unrelated old project may be offline.
    keys = {params.get("assetId"), params.get("referenceId")}
    if kind in {"preview", "export", "track", "sam", "vace"}:
        project = params.get("project", {})
        keys.update(a["assetId"] for a in project.get("audio", []))
        for shot in project.get("shots", [params.get("shot", {})]):
            edit = shot.get("edit", {})
            keys.update([shot.get("sourceAssetId"), edit.get("backgroundId"),
                         edit.get("garmentId"), *shot.get("referenceIds", [])])
    assets = {k: safe_file(home, paths[k]) for k in keys if k}
    last = -1.

    def progress(fraction, message="Arbetar"):
        nonlocal last
        if time.monotonic() - last >= .15 or fraction >= 1:
            db.progress(job_id, fraction, str(message))
            last = time.monotonic()

    result = run(kind, job["params"], assets, out, progress)
    if "file" in result:
        result["file"] = str(result["file"])
    return result


def main():
    home, job_id = Path(os.environ["FILMSTUDIO_HOME"]).resolve(), sys.argv[1]
    if not re.fullmatch("[0-9a-f]{32}", job_id) or sys.stdin.buffer.read(1) != b"1":
        return 2
    target = home / "data" / "working" / (job_id + ".json")
    try:
        payload = {"result": perform(home, job_id)}
        encoded = encode(payload)
    except Exception as exc:
        # Keep URLs, environment variables, prompts and full tracebacks out of state.
        message = str(exc).splitlines()[0][:400] if str(exc) else "Kontrollera modellen eller indata."
        message = re.sub(r"https?://\S+", "[källa]", message)
        message = message.replace(str(home), "[studio]").replace(str(Path.home()), "[hem]")
        encoded = json.dumps({"error": f"{type(exc).__name__} · {message}"})
    target.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
