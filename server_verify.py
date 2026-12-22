"""Generate a scrubbed report from isolated API and real loopback tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from xml.etree import ElementTree

BASE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("FILMSTUDIO_HOME") or BASE).resolve()


def verify():
    cache = HOME / "cache"
    cache.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix="sv-",dir=cache) as folder:
        root = Path(folder)
        xml = root / "results.xml"
        start = time.monotonic()
        env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1",
                   FILMSTUDIO_HOME=str(HOME), PYTHONUTF8="1", TMP=str(root), TEMP=str(root))
        completed = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                    "--basetemp", str(root/"qa"), "--tb=short", "-o", "junit_family=legacy",
                                    "--junitxml", str(xml), "tests/test_server.py", "tests/test_server_live.py"],
                                    cwd=BASE, env=env, timeout=600)
        results = []
        if xml.is_file():
            for case in ElementTree.parse(xml).iter("testcase"):
                status = "Godkänt"
                if case.find("skipped") is not None:
                    status = "Ej testat"
                elif case.find("failure") is not None or case.find("error") is not None:
                    status = "Misslyckat"
                data = {}
                for prop in case.iter("property"):
                    value = prop.attrib["value"]
                    try:
                        data[prop.attrib["name"]] = json.loads(value)
                    except (ValueError,TypeError):
                        data[prop.attrib["name"]] = value
                results.append(dict(name=case.attrib["name"], status=status, seconds=float(case.attrib["time"]),
                                    measurements=data))
        passed = sum(c["status"] == "Godkänt" for c in results)
        status = "Misslyckat" if completed.returncode or not results else "Godkänt" if passed == len(results) else "Delvis"
        report = dict(timestamp=datetime.now(timezone.utc).isoformat(), status=status, seconds=round(time.monotonic()-start,3),
                      passed=passed, total=len(results), tests=results,
                      scope="Isolerad SQLite, syntetiska medier, FFmpeg, FastAPI och lokal uvicorn. Ingen privat mobilfilm. "
                            "Webbläsare och modeller redovisas separat.")
        target = HOME / "reports" / "server.json"
        target.parent.mkdir(exist_ok=True, parents=True)
        pending = target.with_suffix(".tmp")
        pending.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
        pending.replace(target)
        print(f"Serverprov {passed}/{len(results)} · {status}", flush=True)
        return completed.returncode


if __name__ == "__main__":
    sys.exit(verify())
