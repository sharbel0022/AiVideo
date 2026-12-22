"""Filmverkstan HTTP boundary. Bind uvicorn only to 127.0.0.1, one process."""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from db import StudioDB, encode
from server_media import MAX_UPLOAD, RESERVE, ingest, safe_file, safe_name, store_original
from server_queue import Queue
from studio_jobs import artifact, director_status, hardware_load, prepare_transfer, transfer
from server_validation import IDENTIFIER, MAX_JSON, SCHEMA_FILE, placeholders, project_data, validate_job

BASE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("FILMSTUDIO_HOME") or BASE).resolve()
LOG = logging.getLogger("uvicorn.error")
CACHES = ("segments", "render", "inference")
REPORT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".mp4", ".webp", ".wav", ".vtt", ".srt"}


def cache_files(home):
    for name in CACHES:
        folder = home / "cache" / name
        if not folder.is_dir() or folder.resolve() != folder:
            continue
        for path in folder.rglob("*"):
            if path.is_file() and not path.is_symlink() and path.resolve() == path:
                yield path


def cache_size(home):
    total = 0
    for p in cache_files(home):
        try:
            total += p.stat().st_size
        except FileNotFoundError:
            continue
    return total


def import_demo(home, db, state):
    """Only trusted, local demo manifests may link to adjacent demo files."""
    if state.demo_loaded:
        return
    root = home / "exports" / "demo"
    manifest = root / "project.json"
    if not manifest.is_file() or manifest.stat().st_mtime_ns == state.demo_attempt:
        return
    if not state.demo_lock.acquire(blocking=False):
        return
    try:
        if state.demo_loaded or root.resolve() != root or manifest.resolve() != manifest:
            return
        state.demo_attempt = manifest.stat().st_mtime_ns
        if manifest.stat().st_size > MAX_JSON:
            raise ValueError("Demoprojektet är för stort.")
        project = json.loads(manifest.read_text(encoding="utf-8-sig"))
        items = project.pop("_assets", [])
        project = project_data(project)
        if not isinstance(items, list) or not 1 <= len(items) <= 150:
            raise ValueError("Demoprojektet saknar en giltig resurslista.")
        entries = []
        seen = set(db.asset_paths())
        for item in items:
            key = item["id"]
            if not IDENTIFIER.fullmatch(key) or key in seen:
                raise ValueError("Resurs-id i demoprojektet är ogiltigt eller finns redan.")
            seen.add(key)
            path = safe_file(root, safe_name(item["file"]))
            if path.parent != root:
                raise ValueError("Ogiltig demoresurs.")
            entries.append((path, key, item.get("name") or path.name))
        # Bounded parallel decoding for the local demonstration only. The GPU
        # queue is separate and remains strictly serial.
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="demo-media") as pool:
            assets = list(pool.map(lambda row: ingest(home, *row, proxy=False), entries))
        db.demo_save(project, assets)
        state.demo_loaded = True
        state.demo_error = None
    except Exception as e:
        state.demo_error = f"Demoprojektet kunde inte öppnas. {str(e)[:180]}"
        LOG.warning("%s", state.demo_error)
    finally:
        state.demo_lock.release()


def problem(code, reason):
    return JSONResponse({"detail": reason}, status_code=code)


def reject_constant(_):
    raise ValueError("Kontrollera talformatet i JSON-dokumentet.")


async def json_body(req: Request):
    if req.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Skicka data som JSON.")
    raw = await req.body()
    try:
        data = json.loads(raw.decode("utf-8-sig"), parse_constant=reject_constant)
        if not isinstance(data, dict) or "\\u0000" in encode(data):
            raise ValueError()
        encode(data).encode("utf-8")
        return data
    except (ValueError, RecursionError, UnicodeError) as e:
        raise ValueError("Kontrollera att filen innehåller ett giltigt JSON-objekt i UTF-8.") from e


def model_status():
    try:
        from engines import models
        return models()
    except Exception as e:
        LOG.warning("Modellistan kunde inte läsas · %s", type(e).__name__)
        return []


def create_app(home: Path = HOME):
    home = home.resolve()
    db = StudioDB(home)
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        for name in ("data", "data/staging", "exports", "cache", "reports", "logs"):
            folder = home / name
            folder.mkdir(parents=True, exist_ok=True)
            if folder.resolve() != folder:
                raise RuntimeError("Studions katalog får inte peka utanför den valda mappen.")
        old_temp = tempfile.tempdir
        tempfile.tempdir = str(home / "data" / "staging")
        db.migrate()
        state = app.state
        state.demo_loaded = db.demo_loaded()
        state.demo_lock = threading.Lock()
        state.demo_attempt, state.demo_error = None, None
        state.next_refresh = state.next_models = 0.
        state.models, state.cache_bytes = [], 0
        state.queue = Queue(db, home)
        state.queue.start()
        try:
            await run_in_threadpool(import_demo, home, db, state)
            yield
        finally:
            await run_in_threadpool(state.queue.stop)
            tempfile.tempdir = old_temp

    app = FastAPI(title="Filmverkstan", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db = db

    @app.middleware("http")
    async def local_only(req: Request, call_next):
        host = req.headers.get("host", "")
        if (len(req.headers.getlist("host")) != 1
                or not re.fullmatch(r"127\.0\.0\.1(?::[0-9]{1,5})?", host)):
            return problem(403, "Endast 127.0.0.1 är tillåtet.")
        origin = req.headers.get("origin")
        shell_navigation = (req.method == "GET" and req.url.path in ("/", "/reports/latest.html") and
                            req.headers.get("sec-fetch-mode") == "navigate" and
                            req.headers.get("sec-fetch-dest") == "document")
        if ((origin is not None and origin != "http://" + host)
                or (req.headers.get("sec-fetch-site") == "cross-site" and not shell_navigation)):
            return problem(403, "Öppna studion på dess egen lokala adress.")
        if req.method not in {"GET", "HEAD"}:
            if not secrets.compare_digest(req.headers.get("x-session", "").encode(), token.encode()):
                return problem(403, "Sessionen har upphört. Ladda om sidan.")
            upload = req.url.path == "/api/assets"
            cap = MAX_UPLOAD + 1024**2 if upload else MAX_JSON
            length = req.headers.get("content-length", "")
            if not re.fullmatch(r"[0-9]{1,12}", length) or "transfer-encoding" in req.headers:
                return problem(411, "En fast storlek krävs för överföringen.")
            if int(length) > cap:
                return problem(413, "Filen är för stor. Max 4 GiB per mediefil och 20 MiB per projekt.")
            if upload and shutil.disk_usage(home).free < RESERVE + 2 * int(length):
                return problem(507, "För lite ledigt utrymme för import samt 15 GiB marginal.")
        response = await call_next(req)
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; "
                                       "img-src 'self' blob: data:; media-src 'self' blob:; frame-ancestors 'none'; "
                                       "object-src 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Cross-Origin-Resource-Policy": "same-origin", "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store"
        })
        return response

    @app.exception_handler(ValueError)
    async def bad_value(req, exc):
        return problem(422, str(exc)[:320])

    @app.exception_handler(RequestValidationError)
    async def bad_input(req, exc):
        return problem(422, "Kontrollera indata och obligatoriska fält.")

    @app.exception_handler(FileNotFoundError)
    @app.exception_handler(KeyError)
    async def missing(req, exc):
        return problem(404, "Filen, resursen eller projektet saknas.")

    @app.exception_handler(Exception)
    async def unexpected(req, exc):
        LOG.error("Serverfel · %s", type(exc).__name__)
        return problem(500, "Studion kunde inte slutföra åtgärden. Kontrollera installationen och diskutrymmet.")

    @app.get("/health")
    @app.get("/api/health")
    def health():
        ok = app.state.queue.thread.is_alive()
        with db.connect() as con:
            con.execute("SELECT singleton FROM settings").fetchone()
        return JSONResponse({"ok": ok, "service": "Filmverkstan", "worker": ok}, status_code=200 if ok else 503)

    @app.post("/api/stop")
    def stop():
        server = getattr(app.state, "server", None)
        if server is None:
            raise HTTPException(409, "Den här processen hanteras utanför startaren.")
        server.should_exit = True
        return {"ok": True}

    @app.get("/api/state")
    def state_info():
        state = app.state
        import_demo(home, db, state)
        now = time.monotonic()
        if now >= state.next_models:
            state.models = model_status()
            state.next_models = now + 5
        if now >= state.next_refresh:
            state.cache_bytes = cache_size(home)
            state.next_refresh = now + 8
        snapshot = db.snapshot()
        # A registered ID can outlive a file when a volume was moved or disconnected.
        paths = db.asset_paths()
        ids = {key for key, path in paths.items() if (home / path).is_file()}
        snapshot["assets"] = [asset for asset in snapshot["assets"] if asset["id"] in ids]
        for project in snapshot["projects"]:
            placeholders(project, ids)
        return JSONResponse(dict(snapshot, token=token, models=state.models, hardware=hardware_load(),
                                 cacheBytes=state.cache_bytes, demoError=state.demo_error))

    @app.get("/api/director")
    def director_info():
        return director_status(home)

    @app.get("/api/director/transfer/{jid}")
    def transfer_info(jid: str):
        return transfer(db, home, jid)[0]

    @app.get("/api/artifacts/{jid}/{name}")
    def studio_artifact(jid: str, name: str):
        return FileResponse(artifact(db, home, jid, name))

    @app.post("/api/settings")
    async def settings(req: Request):
        data = await json_body(req)
        name = data.get("name")
        if set(data) != {"name"} or not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError("Ange ett studionamn med 1–80 tecken.")
        return await run_in_threadpool(db.settings_save, {"name": name.strip()})

    @app.get("/api/schema")
    @app.get("/project.schema.json")
    def schema():
        return FileResponse(SCHEMA_FILE, media_type="application/json")

    def write_project(data, imported):
        project = project_data(data, imported=imported)
        db.project_save(project)
        return JSONResponse(placeholders(project, db.asset_paths()))

    @app.post("/api/projects")
    @app.post("/api/import")
    async def project_save(req: Request):
        return await run_in_threadpool(write_project, await json_body(req), req.url.path == "/api/import")

    @app.get("/api/projects/{pid}/versions")
    def versions(pid: str):
        return db.project_history(pid)

    @app.get("/api/projects/{pid}/versions/{revision}")
    def version(pid: str, revision: int):
        return JSONResponse(placeholders(db.project_history(pid, revision), db.asset_paths()))

    def import_asset(file: UploadFile):
        aid, path, digest = store_original(home, file.file, file.filename or "", file.size)
        try:
            asset = ingest(home, path, aid, file.filename, digest)
            db.asset_save(asset)
        except Exception:
            # Only the rejected staging copy created by this request, never the source.
            path.unlink(missing_ok=True)
            raise
        if asset["display"]["kind"] == "video":
            # Failure to enqueue must never undo a successful media import.
            try:
                db.submit("analyze", {"assetId": aid})
                app.state.queue.wake.set()
            except Exception as exc:
                LOG.warning("Manuell analys krävs · %s", type(exc).__name__)
        return asset["display"]

    @app.post("/api/assets")
    async def upload(req: Request):
        async with req.form(max_files=1, max_fields=0, max_part_size=1024**2) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise ValueError("Välj en mediefil att importera.")
            return await run_in_threadpool(import_asset, file)

    @app.get("/api/assets/{aid}/{role}")
    def asset(aid: str, role: str):
        row = db.asset(aid)
        field = {"download": "path", "play": "proxy", "thumb": "thumb", "timing": "timing"}.get(role)
        if not field or not row[field]:
            raise HTTPException(404, "Den här filversionen saknas.")
        path = safe_file(home, row[field])
        name = None
        if role == "download":
            name = json.loads(row["display"])["name"]
            if not name.lower().endswith(path.suffix.lower()):
                name += path.suffix
        return FileResponse(path, filename=name)

    @app.post("/api/open-folder")
    async def open_folder(req: Request):
        data = await json_body(req)
        if set(data) != {"assetId"} or not isinstance(data["assetId"], str):
            raise ValueError("Välj en fil i studion.")
        target = safe_file(home, db.asset(data["assetId"])["path"])
        if os.name != "nt":
            raise HTTPException(409, "Utforskaren kräver Windows.")
        subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "explorer.exe"), "/select,", str(target)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True}

    def submit_job(data):
        kind, params = validate_job(data, db.asset_paths())
        prepare_transfer(db, home, kind, params)
        job = db.submit(kind, params)
        app.state.queue.wake.set()
        return JSONResponse(job)

    @app.post("/api/jobs")
    async def jobs(req: Request):
        return await run_in_threadpool(submit_job, await json_body(req))

    @app.get("/api/jobs/{jid}")
    def job(jid: str):
        return JSONResponse(db.lookup(jid))

    @app.post("/api/jobs/{jid}/{action}")
    def update_job(jid: str, action: str):
        changed = db.change(jid, action)
        app.state.queue.wake.set()
        return JSONResponse(changed)

    @app.post("/api/cache/clear")
    def clear_cache():
        lock = app.state.queue.serial
        if not lock.acquire(blocking=False):
            raise HTTPException(409, "Vänta tills pågående jobb är klart innan du tömmer cachen.")
        try:
            count = 0
            for file in cache_files(home):
                size = file.stat().st_size
                file.unlink()
                count += size
            app.state.next_refresh = 0
            return {"removedBytes": count, "cacheBytes": cache_size(home)}
        finally:
            lock.release()

    @app.get("/reports/{name:path}")
    @app.get("/exports/demo/{name:path}")
    def reports(name: str, req: Request):
        is_report = req.url.path.startswith("/reports/")
        root = home / ("reports" if is_report else "exports/demo")
        if (not re.fullmatch(r"[\w .\-/]+", name) or ".." in name or name.startswith("/") or
                (Path(name).suffix.lower() not in REPORT_EXTENSIONS and
                 not (is_report and name in {"latest.html", "latest.json"}))):
            raise HTTPException(404, "Den filen går inte att visa.")
        return FileResponse(safe_file(root, name))

    app.mount("/", StaticFiles(directory=BASE / "dist", html=True, check_dir=False), name="studio")
    return app


app = create_app()
