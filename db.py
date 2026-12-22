"""SQLite persistence. One logical writer per short transaction; never run inference inside it."""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
import zlib
from contextlib import contextmanager
from pathlib import Path

# Fresh schema. Rollback requires a backup of data/ and exports/ with Filmverkstan
# stopped. Never downgrade a newer database, nor drop/recreate existing user tables.
MIGRATIONS = [
    """
    CREATE TABLE assets (
        id TEXT PRIMARY KEY NOT NULL,
        path TEXT NOT NULL UNIQUE,
        proxy TEXT NOT NULL,
        thumb TEXT,
        timing TEXT,
        sha256 TEXT NOT NULL CHECK(length(sha256)=64),
        display TEXT NOT NULL CHECK(json_valid(display)),
        created REAL NOT NULL
    );
    CREATE INDEX assets_recent ON assets(created DESC);
    CREATE TABLE projects (
        id TEXT PRIMARY KEY NOT NULL,
        metadata TEXT NOT NULL CHECK(json_valid(metadata)),
        revision INTEGER NOT NULL CHECK(revision>0),
        updated REAL NOT NULL
    );
    CREATE INDEX projects_recent ON projects(updated DESC);
    CREATE TABLE shots (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        id TEXT NOT NULL,
        position INTEGER NOT NULL CHECK(position>=0),
        document TEXT NOT NULL CHECK(json_valid(document)),
        PRIMARY KEY(project_id,id),
        UNIQUE(project_id,position)
    );
    CREATE TABLE revisions (
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL CHECK(revision>0),
        created REAL NOT NULL,
        title TEXT NOT NULL,
        snapshot BLOB NOT NULL,
        PRIMARY KEY(project_id,revision)
    );
    CREATE TABLE settings (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        preferences TEXT NOT NULL CHECK(json_valid(preferences)),
        demo_id TEXT REFERENCES projects(id) ON DELETE RESTRICT
    );
    INSERT INTO settings(singleton,preferences) VALUES (1,'{}');
    CREATE TABLE jobs (
        id TEXT PRIMARY KEY NOT NULL,
        kind TEXT NOT NULL,
        params TEXT NOT NULL CHECK(json_valid(params)),
        created REAL NOT NULL,
        priority INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('queued','running','done','failed','cancelled')),
        progress REAL NOT NULL CHECK(progress>=0 AND progress<=1),
        message TEXT NOT NULL,
        result TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(result)),
        cancel INTEGER NOT NULL DEFAULT 0 CHECK(cancel IN (0,1))
    );
    CREATE INDEX jobs_next ON jobs(status,priority,created);
    CREATE INDEX jobs_recent ON jobs(created DESC);
    CREATE UNIQUE INDEX jobs_single_running ON jobs(status) WHERE status='running';
    """
]


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def asset_data(row):
    return json.loads(row["display"])


def job_data(row):
    if not row:
        raise KeyError("Jobbet saknas.")
    job = {k: row[k] for k in ("id", "kind", "status", "progress", "message", "created", "priority")}
    job.update(params=json.loads(row["params"]), result=json.loads(row["result"]))
    return job


def add_asset(con, info):
    con.execute("INSERT INTO assets(id,path,proxy,thumb,timing,sha256,display,created) "
                "VALUES(:id,:path,:proxy,:thumb,:timing,:sha256,:display,:created)",
                {**info, "display": encode(info["display"]), "created": time.time()})


def project_document(con, row):
    shots = con.execute("SELECT document FROM shots WHERE project_id=? ORDER BY position", (row["id"],))
    return {**json.loads(row["metadata"]), "shots": [json.loads(s[0]) for s in shots]}


def save_project(con, project):
    meta = project.copy()
    shots = meta.pop("shots")
    meta.pop("missingAssets", None)
    pid = meta["projectId"]
    existing = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    rev = 1
    if existing:
        old = project_document(con, existing)
        if old == dict(meta, shots=shots):
            return existing["revision"]
        con.execute("INSERT INTO revisions VALUES(?,?,?,?,?)",
                    (pid, existing["revision"], existing["updated"], old["title"],
                     zlib.compress(encode(old).encode("utf-8"), level=3)))
        rev = existing["revision"] + 1
        con.execute("DELETE FROM shots WHERE project_id=?", (pid,))
    con.execute("INSERT INTO projects VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "metadata=excluded.metadata, revision=excluded.revision, updated=excluded.updated",
                (pid, encode(meta), rev, time.time()))
    con.executemany("INSERT INTO shots VALUES(?,?,?,?)",
                    ((pid, shot["id"], i, encode(shot)) for i, shot in enumerate(shots)))
    return rev


class StudioDB:
    def __init__(self, home: Path):
        self.path = home / "data" / "filmverkstan.sqlite3"

    @contextmanager
    def connect(self, write=False):
        con = sqlite3.connect(self.path, timeout=8)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    def migrate(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        con = sqlite3.connect(self.path, timeout=8)
        try:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("PRAGMA journal_mode=WAL")
            current = con.execute("PRAGMA user_version").fetchone()[0]
            if current > len(MIGRATIONS):
                raise RuntimeError("Den lokala databasen kräver en nyare version av Filmverkstan.")
            for i, sql in enumerate(MIGRATIONS[current:], current+1):
                con.executescript(f"BEGIN IMMEDIATE;\n{sql}\nPRAGMA user_version={i};\nCOMMIT;")
        finally:
            con.close()

    def recover(self):
        with self.connect(True) as con:
            # A terminated process may have transmitted its payload already.
            con.execute("""UPDATE jobs SET status='cancelled', cancel=1,
                       message='Granska överföringen igen. Ingen automatisk omstart.'
                       WHERE status IN ('queued','running') AND
                       (kind='codex_image' OR (kind='direct' AND json_extract(params,'$.provider')!='offline'))""")
            con.execute("UPDATE jobs SET status='cancelled', message='Avbrutet' WHERE status='running' AND cancel=1")
            con.execute("UPDATE jobs SET status='queued', message='Återupptas efter omstart' WHERE status='running'")

    def snapshot(self):
        with self.connect() as con:
            return dict(
                projects=[project_document(con, r) for r in con.execute("SELECT * FROM projects ORDER BY updated DESC")],
                assets=[asset_data(r) for r in con.execute("SELECT display FROM assets ORDER BY created DESC")],
                jobs=[job_data(r) for r in con.execute(
                    "SELECT * FROM jobs WHERE status IN ('queued','running') "
                    "OR id IN (SELECT id FROM jobs ORDER BY created DESC LIMIT 50) "
                    "ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,"
                    "CASE status WHEN 'queued' THEN priority END, created DESC")],
                settings=json.loads(con.execute("SELECT preferences FROM settings").fetchone()[0])
            )

    def asset(self, asset_id):
        with self.connect() as con:
            row = con.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
            if not row:
                raise KeyError("Resursen saknas.")
            return dict(row)

    def asset_paths(self):
        with self.connect() as con:
            return dict(con.execute("SELECT id,path FROM assets"))

    def asset_save(self, info):
        with self.connect(True) as con:
            add_asset(con, info)

    def project_save(self, project):
        with self.connect(True) as con:
            return save_project(con, project)

    def project_history(self, pid, revision=None):
        with self.connect() as con:
            head = con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
            if not head:
                raise KeyError("Projektet saknas.")
            if revision is None:
                rows = con.execute("SELECT revision,created,title FROM revisions WHERE project_id=? "
                                   "ORDER BY revision DESC LIMIT 250", (pid,))
                return [dict(revision=head["revision"], created=head["updated"], title=json.loads(head["metadata"])["title"]),
                        *(dict(r) for r in rows)]
            if revision == head["revision"]:
                return project_document(con, head)
            row = con.execute("SELECT snapshot FROM revisions WHERE project_id=? AND revision=?", (pid, revision)).fetchone()
            if not row:
                raise KeyError("Versionen saknas.")
            return json.loads(zlib.decompress(row[0]))

    def settings_save(self, updates):
        with self.connect(True) as con:
            prefs = json.loads(con.execute("SELECT preferences FROM settings").fetchone()[0])
            prefs.update(updates)
            con.execute("UPDATE settings SET preferences=?", (encode(prefs),))
            return prefs

    def demo_loaded(self):
        with self.connect() as con:
            return bool(con.execute("SELECT demo_id FROM settings").fetchone()[0])

    def demo_save(self, project, assets):
        with self.connect(True) as con:
            if con.execute("SELECT demo_id FROM settings").fetchone()[0]:
                return
            if con.execute("SELECT 1 FROM projects WHERE id=?", (project["projectId"],)).fetchone():
                project = dict(project, projectId=uuid.uuid4().hex)
            for asset in assets:
                add_asset(con, asset)
            save_project(con, project)
            con.execute("UPDATE settings SET demo_id=?", (project["projectId"],))

    def submit(self, kind, params):
        job_id = uuid.uuid4().hex
        with self.connect(True) as con:
            if con.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] >= 100:
                raise ValueError("Kön är full. Vänta tills ett jobb är klart.")
            con.execute("INSERT INTO jobs(id,kind,params,created,priority,status,progress,message) "
                        "VALUES(?,?,?,?,(SELECT coalesce(max(priority),0)+1 FROM jobs),'queued',0,'I kö')",
                        (job_id, kind, encode(params), time.time()))
            return job_data(con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())

    def claim(self):
        with self.connect(True) as con:
            row = con.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY priority,created LIMIT 1").fetchone()
            if row:
                con.execute("UPDATE jobs SET status='running',message='Startar',progress=0 WHERE id=?", (row[0],))
                return job_data(con.execute("SELECT * FROM jobs WHERE id=?", (row[0],)).fetchone())

    def lookup(self, jid):
        with self.connect() as con:
            return job_data(con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())

    def change(self, jid, action):
        with self.connect(True) as con:
            row = con.execute("SELECT status,priority,kind,params FROM jobs WHERE id=?", (jid,)).fetchone()
            if not row:
                raise KeyError("Jobbet saknas.")
            status = row["status"]
            if action == "resume" and status in ("cancelled","failed"):
                if row["kind"] == "codex_image" or (row["kind"] == "direct" and
                        json.loads(row["params"])["provider"] != "offline"):
                    raise ValueError("Kontrollera utfallet och godkänn ett nytt jobb i AI-regi.")
                con.execute("UPDATE jobs SET status='queued',cancel=0,message='Återupptas' WHERE id=?", (jid,))
            elif action == "cancel" and status in ("queued","running"):
                if status == "queued":
                    con.execute("UPDATE jobs SET status='cancelled',cancel=1,message='Avbrutet' WHERE id=?", (jid,))
                else:
                    con.execute("UPDATE jobs SET cancel=1,message='Avbryter…' WHERE id=?", (jid,))
            elif action in ("up","down") and status == "queued":
                query = ("SELECT id,priority FROM jobs WHERE status='queued' AND priority<? ORDER BY priority DESC LIMIT 1"
                         if action == "up" else
                         "SELECT id,priority FROM jobs WHERE status='queued' AND priority>? ORDER BY priority LIMIT 1")
                other = con.execute(query, (row["priority"],)).fetchone()
                if other:
                    con.executemany("UPDATE jobs SET priority=? WHERE id=?",
                                    [(other["priority"], jid), (row["priority"], other["id"])])
            else:
                raise ValueError("Åtgärden gäller inte jobbets nuvarande status.")
            return job_data(con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())

    def cancelled(self, jid):
        with self.connect() as con:
            row = con.execute("SELECT cancel FROM jobs WHERE id=?", (jid,)).fetchone()
            return not row or bool(row[0])

    def progress(self, jid, fraction, message):
        with self.connect(True) as con:
            con.execute("UPDATE jobs SET progress=?,message=? WHERE id=? AND status='running' AND cancel=0",
                        (max(0., min(float(fraction), .999)), message[:300], jid))

    def finish(self, jid, status, message, result=None, asset=None):
        with self.connect(True) as con:
            if con.execute("SELECT cancel FROM jobs WHERE id=?", (jid,)).fetchone()[0]:
                status, message, result, asset = "cancelled", "Avbrutet", {}, None
            if asset is not None and status == "done":
                add_asset(con, asset)
            con.execute("UPDATE jobs SET status=?,message=?,result=?,"
                        "progress=CASE WHEN ?='done' THEN 1 ELSE progress END WHERE id=?",
                        (status, message[:600], encode(result or {}), status, jid))
