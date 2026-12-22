"""One durable, serial queue. Only a job's own worker and descendants can be stopped."""
from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import psutil

from server_media import ingest
from server_validation import project_data

LOG = logging.getLogger("uvicorn.error")
BASE = Path(__file__).resolve().parent


def windows_job(proc):
    """Kill-on-close guards against orphaned GPU/FFmpeg processes on Windows."""
    if os.name != "nt":
        return None
    from ctypes import wintypes as wt

    class Limits(ctypes.Structure):
        _fields_ = [
            ("perprocess", ctypes.c_longlong), ("perjob", ctypes.c_longlong),
            ("flags", wt.DWORD), ("wsmin", ctypes.c_size_t), ("wsmax", ctypes.c_size_t),
            ("active", wt.DWORD), ("affinity", ctypes.c_size_t), ("priority", wt.DWORD),
            ("schedule", wt.DWORD), ("io", ctypes.c_ulonglong * 6),
            ("mem", ctypes.c_size_t * 4)
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wt.HANDLE
    kernel.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        return None
    limits = Limits()
    limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            and kernel.AssignProcessToJobObject(handle, int(proc._handle))):
        kernel.CloseHandle(handle)
        return None
    return lambda: kernel.CloseHandle(handle)


def stop_process(proc, close_handle):
    if close_handle:
        close_handle()
    elif proc.poll() is None:
        try:
            parent = psutil.Process(proc.pid)
            children = parent.children(recursive=True)
            for p in [parent, *children]:
                try:
                    p.terminate()
                except psutil.NoSuchProcess:
                    continue
        except psutil.NoSuchProcess:
            pass
    if proc.poll() is None:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


class Meter:
    """System VRAM includes other applications. Worker RSS includes its subprocesses."""
    def __init__(self, pid):
        self.started = time.monotonic()
        self.process = psutil.Process(pid)
        self.ram, self.vram = 0, None
        self.free = psutil.virtual_memory().available
        self.nvml = None
        try:
            import pynvml
            pynvml.nvmlInit()
            self.nvml = pynvml
            self.device = pynvml.nvmlDeviceGetHandleByIndex(0)
        except Exception:
            self.close()

    def sample(self):
        try:
            procs = [self.process, *self.process.children(recursive=True)]
            self.ram = max(self.ram, sum(p.memory_info().rss for p in procs if p.is_running()))
        except psutil.Error:
            pass
        self.free = min(self.free, psutil.virtual_memory().available)
        if self.nvml:
            try:
                self.vram = max(self.vram or 0, self.nvml.nvmlDeviceGetMemoryInfo(self.device).used)
            except self.nvml.NVMLError:
                self.close()

    def close(self):
        if self.nvml:
            try:
                self.nvml.nvmlShutdown()
            except self.nvml.NVMLError:
                LOG.warning("Kunde inte stänga NVML efter mätning.")
            self.nvml = None

    def summary(self):
        return dict(wallSeconds=round(time.monotonic()-self.started, 3),
                    workerPeakRSS=self.ram, systemPeakVRAM=self.vram, systemFreeRAMMin=self.free)


class Queue:
    def __init__(self, db, home):
        self.db = db
        self.home = home
        self.wake = threading.Event()
        self.exiting = threading.Event()
        self.serial = threading.Lock()
        self.thread = threading.Thread(target=self.loop, name="filmverkstan-queue", daemon=True)
        self.working = home / "data" / "working"

    def start(self):
        self.working.mkdir(exist_ok=True, parents=True)
        self.db.recover()
        self.thread.start()
        self.wake.set()

    def stop(self):
        self.exiting.set()
        self.wake.set()
        self.thread.join(timeout=15)

    def loop(self):
        while not self.exiting.is_set():
            self.wake.wait(timeout=5)
            self.wake.clear()
            while not self.exiting.is_set():
                with self.serial:
                    job = self.db.claim()
                    if not job:
                        break
                    try:
                        self.execute(job)
                    except Exception as exc:
                        LOG.error("Köfel i %s · %s", job["kind"], type(exc).__name__)
                        self.db.finish(job["id"], "failed", f"{type(exc).__name__} · {str(exc)[:240]}")

    def execute(self, job):
        home, jid = self.home, job["id"]
        temp = self.working / (jid + ".json")
        temp.unlink(missing_ok=True)
        env = dict(os.environ, FILMSTUDIO_HOME=str(home), PYTHONUTF8="1", HF_HUB_DISABLE_TELEMETRY="1")
        env.pop("CODEX_API_KEY", None)
        if job["kind"] != "direct" or job["params"].get("provider") != "api":
            env.pop("OPENAI_API_KEY", None)
        proc = subprocess.Popen([sys.executable, "-B", str(BASE / "server_worker.py"), jid],
                                cwd=BASE, env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        guard, meter = None, None
        try:
            guard = windows_job(proc)
            meter = Meter(proc.pid)
            proc.stdin.write(b"1")
            proc.stdin.close()
            while proc.poll() is None:
                if self.exiting.wait(.2) or self.db.cancelled(jid):
                    break
                meter.sample()
                if meter.free < 512 * 1024**2:
                    raise RuntimeError("För lite ledigt arbetsminne. Stäng andra program och återuppta jobbet.")
        finally:
            stop_process(proc, guard)
            if meter:
                meter.close()
        if self.db.cancelled(jid):
            self.db.finish(jid, "cancelled", "Avbrutet")
            return
        if self.exiting.is_set():
            self.db.finish(jid, "queued", "Återupptas vid start")
            return
        if proc.returncode or not temp.is_file():
            raise RuntimeError(f"Arbetaren stoppades, kod {proc.returncode}. Kontrollera minne och installation.")
        payload = json.loads(temp.read_text(encoding="utf-8"))
        temp.unlink(missing_ok=True)
        if "error" in payload:
            self.db.finish(jid, "failed", payload["error"], {"metrics": meter.summary()})
            return
        result, media = payload["result"], None
        result.setdefault("metrics", {}).update(meter.summary())
        if "project" in result:
            result["project"] = project_data(result["project"])
        if "file" in result:
            file = Path(result.pop("file")).resolve()
            if not file.is_relative_to(home / "exports" / jid) or not file.is_file():
                raise RuntimeError("Arbetaren returnerade inte en ny fil i jobbets exportmapp.")
            self.db.progress(jid, .999, "Kontrollerar resultatet")
            media = ingest(home, file, uuid.uuid4().hex, file.name, proxy=False)
            result.update(assetId=media["id"], size=file.stat().st_size)
        self.db.finish(jid, "done", "Klart", result, media)
