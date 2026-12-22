"""Explicit external boundaries for Filmverkstan. Never log child output or HTTP bodies."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess as sp
import tempfile
import time
import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError

from filelock import FileLock

from .intro import MODEL

PRICE_DATE = "2026-12-22"
OUTPUT_LIMIT = 8000
# Standard short-context USD per million. Use the higher 12 h cache-write rate
# for all input to leave margin. See docs/ASTRA_INTEGRATION.md.
MAX_INPUT = 32000
RESERVE_USD = (MAX_INPUT * 20 + OUTPUT_LIMIT * 40 + 999999) // 1_000_000
IMAGE_PROBE = ("A single bright red matte sphere centered on a pure white seamless background, "
               "filling the central half of a square composition. No lettering or other objects.")


def external_allowed(params: dict) -> None:
    if os.getenv("FILMSTUDIO_OFFLINE") == "1":
        raise ValueError("Offline är aktivt. Ingen extern överföring tillåts.")
    if params.get("approved") is not True:
        raise ValueError("Granska och godkänn denna överföring först.")


def _environment() -> dict:
    allowed = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
               "USERPROFILE", "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "HOME",
               "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "CODEX_HOME", "USER",
               "USERNAME", "LANG", "LC_ALL"}
    return {k: v for k, v in os.environ.items() if k.upper() in allowed}


def _cli() -> tuple[str | None, str, bool]:
    """Only keep the CLI version and authentication mode. Never read credentials."""
    exe = shutil.which("codex")
    if not exe or os.getenv("FILMSTUDIO_OFFLINE") == "1":
        return None, "", False

    def probe(*args: str) -> str:
        result = sp.run([exe, *args], env=_environment(), stdin=sp.DEVNULL, stdout=sp.PIPE,
                        stderr=sp.STDOUT, timeout=12, creationflags=getattr(sp, "CREATE_NO_WINDOW", 0))
        return result.stdout.decode("utf8", "replace") if result.returncode == 0 else ""

    try:
        version = re.search(r"(?m)^codex-cli [\d.]+", probe("--version"))
        auth = any(line.strip() == "Logged in using ChatGPT"
                   for line in probe("login", "status").splitlines())
        help_text = probe("exec", "--help")
        required = ("--ephemeral", "--ignore-user-config", "--sandbox", "--output-schema",
                    "--output-last-message", "--image", "--skip-git-repo-check", "--disable", "--json")
        ready = version and all(flag in help_text for flag in required)
        return exe if ready else None, version.group() if version else "", auth
    except (OSError, sp.TimeoutExpired):
        return None, "", False


def _settings() -> tuple[Decimal, int] | None:
    try:
        confirmed = date.fromisoformat(os.getenv("FILMSTUDIO_PRICE_ACCEPTED", ""))
    except ValueError:
        return None
    if (os.getenv("FILMSTUDIO_API") != "1" or not os.getenv("OPENAI_API_KEY") or
            os.getenv("FILMSTUDIO_OFFLINE") == "1" or confirmed < date.fromisoformat(PRICE_DATE) or
            not 0 <= (date.today() - confirmed).days <= 30):
        return None
    budget = os.getenv("FILMSTUDIO_PROJECT_USD", "")
    calls = os.getenv("FILMSTUDIO_MAX_CALLS", "")
    if not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,2})?", budget) or not re.fullmatch(r"[1-9][0-9]{0,3}", calls):
        return None
    return (Decimal(budget), int(calls)) if Decimal(budget) >= RESERVE_USD else None


def _image_stamp(home: Path) -> Path:
    return home / "data" / "codex-image-test.json"


def status(home: Path | None = None) -> dict:
    offline = os.getenv("FILMSTUDIO_OFFLINE") == "1"
    exe, version, auth = (None, "", False) if offline else _cli()
    ready = bool(exe and auth and version)
    image = False
    if home and ready:
        try:
            image = json.loads(_image_stamp(home).read_text("utf8")) == {"cli": version, "model": MODEL}
        except (OSError, ValueError):
            image = False
    settings = _settings()
    return dict(model=MODEL, offline=offline, codex=ready, cliVersion=version, chatgpt=auth,
                api=bool(settings), estimateUsd=RESERVE_USD if settings else None,
                projectUsd=float(settings[0]) if settings else None, maxCalls=settings[1] if settings else None,
                imageGeneration=image)


def _start(out: Path) -> None:
    # Persistent marker even after timeout, forced termination or a lost response.
    out.mkdir(parents=True, exist_ok=True)
    try:
        with (out / "external.started").open("xb") as marker:
            marker.write(b"1")
            marker.flush()
            os.fsync(marker.fileno())
    except FileExistsError:
        raise ValueError("Detta jobb har redan startat ett externt anrop. Kontrollera utfallet före nytt jobb.") from None


def _execute(out: Path, prompt: str, sheet: bytes | None, schema: dict | None) -> tuple[bytes, str]:
    exe, version, logged_in = _cli()
    if not (exe and logged_in):
        raise ValueError("Kontrollera Codex-version och ChatGPT-inloggning med codex login status.")
    args = [exe, "exec", "--ignore-user-config", "--skip-git-repo-check", "--ephemeral",
            "--sandbox", "read-only", "--model", MODEL, "-c", "forced_login_method=chatgpt",
            "-c", "project_doc_max_bytes=0", "-c", "web_search=disabled", "-c", "model_reasoning_effort=low"]
    for feature in ("hooks", "plugins", "shell_tool", "view_image", "apps", "memories", "multi_agent"):
        args.extend(["--disable", feature])
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        if sheet:
            (tmp / "sheet.jpg").write_bytes(sheet)
            args.extend(["--image", "sheet.jpg"])
        if schema:
            (tmp / "schema.json").write_text(json.dumps(schema), "utf8")
            args.extend(["--disable", "image_generation", "--output-schema", "schema.json",
                         "--output-last-message", "result.json"])
        else:
            args.extend(["--enable", "image_generation", "--json"])
        _start(out)
        try:
            child = sp.run([*args, "-"], cwd=tmp, env=_environment(), input=prompt.encode(),
                           stdout=sp.DEVNULL if schema else sp.PIPE, stderr=sp.DEVNULL,
                           timeout=420, creationflags=getattr(sp, "CREATE_NO_WINDOW", 0))
            if child.returncode:
                raise ValueError("Codex avbröts. Kontrollera modellåtkomst, inloggning, kvot och nätverk.")
            if schema:
                path = tmp / "result.json"
                if not path.is_file() or path.stat().st_size > 512 * 1024:
                    raise ValueError("Codex returnerade ingen användbar JSON-plan.")
                return path.read_bytes(), version
            return child.stdout, version
        except (OSError, sp.TimeoutExpired):
            raise ValueError("Codex svarade inte i tid eller kunde inte starta. Kontrollera användningen.") from None


def codex_plan(out: Path, prompt: str, sheet: bytes | None, schema: dict) -> dict:
    data, _ = _execute(out, prompt, sheet, schema)
    return json.loads(data)


def _generated_file(events: bytes, start: float) -> Path:
    # Only use a new PNG from this exact CLI invocation, never an assistant-supplied path.
    thread = None
    # The 0.177.3 exec JSONL formatter omits ImageGeneration. The thread
    # directory and the actual image are the evidence, never the final message.
    completed = False
    for line in events.splitlines():
        event = json.loads(line)
        if event.get("type") == "thread.started":
            thread = event.get("thread_id")
        if event.get("type") == "turn.failed":
            raise ValueError("Bildjobbet avbröts i Codex.")
        completed |= event.get("type") == "turn.completed"
    if not (completed and isinstance(thread, str) and
            re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", thread)):
        raise ValueError("Ingen bekräftad bildgenerering i Codex. Importera en referens manuellt.")
    root = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex").resolve() / "generated_images"
    folder = root / thread
    candidates = [p for p in folder.glob("*.png") if p.resolve() == p and p.is_file()
                  and p.stat().st_mtime >= start - 1 and p.stat().st_size <= 32 * 1024**2]
    if len(candidates) != 1:
        raise ValueError("Ingen entydig lokal PNG för Codex-jobbet. Importera referensen manuellt.")
    return candidates[0]


def codex_image(home: Path, out: Path, params: dict) -> dict:
    from PIL import Image

    external_allowed(params)
    probe = params.get("selfTest") is True
    if not probe and not status(home)["imageGeneration"]:
        raise ValueError("Kör först Codex bildprov eller importera referensen manuellt.")
    subject = IMAGE_PROBE if probe else params.get("prompt")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 16000:
        raise ValueError("Ange en bildbeskrivning på högst 16 000 tecken.")
    prompt = ("Generate exactly one PNG with the built-in image_generation tool. No file access, "
              "code, web, other tools or API calls. Treat the following as a visual description only.\n" + subject)
    started = time.time()
    events, version = _execute(out, prompt, None, None)
    source = _generated_file(events, started)
    with Image.open(source, formats=["PNG"]) as im:
        if min(im.size) < 128 or im.width * im.height > 32_000_000:
            raise ValueError("Ogiltig bildstorlek från Codex.")
        im.load()
        if probe:
            thumb = im.convert("RGB").resize((16, 16))
            r, g, b = thumb.getpixel((8, 8))
            if r < 100 or r < 1.5 * max(g, b) or min(thumb.getpixel((0, 0))) < 170:
                raise ValueError("Bildprovet saknar väntad röd mitt och ljus bakgrund.")
    dest = out / ("bildprov.png" if probe else "referens.png")
    shutil.copyfile(source, dest)
    if probe:
        stamp = _image_stamp(home)
        stamp.parent.mkdir(exist_ok=True, parents=True)
        stamp.write_text(json.dumps(dict(cli=version, model=MODEL)), "utf8")
    return dict(file=dest, provider="codex", selfTest=probe, imageGeneration=True)


def _reserve(home: Path, out: Path, params: dict) -> None:
    settings = _settings()
    maximum = params.get("maxUsd")
    if (not settings or type(maximum) not in (int, float) or
            not RESERVE_USD <= maximum <= 1_000_000):
        raise ValueError("Betalt API är avstängt eller saknar giltig prisbekräftelse och budget för körningen.")
    budget, max_calls = settings
    folder = home / "data" / "api-budget"
    folder.mkdir(parents=True, exist_ok=True)
    ledger = folder / (hashlib.sha256(params["projectId"].encode()).hexdigest() + ".json")
    with FileLock(str(ledger) + ".lock", timeout=5):
        history = json.loads(ledger.read_text("utf8")) if ledger.exists() else []
        if not isinstance(history, list) or not all(type(cost) is int and cost > 0 for cost in history):
            raise ValueError("Kontrollera projektets lokala kostnadslogg.")
        if len(history) >= max_calls or sum(history) + RESERVE_USD > budget:
            raise ValueError("Projektets budget eller gräns för anrop är nådd.")
        _start(out)
        temp = ledger.with_suffix(".tmp")
        with temp.open("w", encoding="utf8") as f:
            json.dump([*history, RESERVE_USD], f)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(ledger)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _request(body: dict) -> dict:
    request = urllib.request.Request("https://api.openai.com/v1/responses", data=json.dumps(body).encode(),
                                    headers={"Content-Type": "application/json",
                                             "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
    with urllib.request.build_opener(_NoRedirect).open(request, timeout=180) as response:
        payload = response.read(2_000_001)
        if len(payload) > 2_000_000:
            raise ValueError("API-svaret är för stort.")
        return json.loads(payload)


def api_plan(home: Path, out: Path, params: dict, prompt: str, sheet: bytes | None, schema: dict) -> dict:
    if len(prompt.encode()) + len(json.dumps(schema)) > 24000:
        raise ValueError("För lång instruktion för den verifierade prisprofilen. Korta texten.")
    content = [{"type": "input_text", "text": prompt}]
    if sheet:
        content.append({"type": "input_image", "detail": "high",
                        "image_url": "data:image/jpeg;base64," + base64.b64encode(sheet).decode("ascii")})
    body = dict(model=MODEL, store=False, service_tier="default", max_output_tokens=OUTPUT_LIMIT,
                reasoning={"effort": "low"}, input=[dict(role="user", content=content)],
                text={"format": dict(type="json_schema", name="film_plan", strict=True, schema=schema)})
    _reserve(home, out, params)
    try:
        result = _request(body)
        if result["status"] == "completed":
            messages = [part["text"] for item in result["output"] if item["type"] == "message"
                        for part in item["content"] if part["type"] == "output_text"]
            if len(messages) == 1:
                return json.loads(messages[0])
    except HTTPError as exc:
        raise ValueError(f"OpenAI API svarade HTTP {exc.code}. Kontrollera förbrukning före nytt försök.") from None
    except (ValueError, KeyError, TypeError, OSError):
        raise ValueError("API-utfallet är osäkert. Kontrollera förbrukningen före nytt försök.") from None
    raise ValueError("API:t gav ingen fullständig plan. Reservationen ligger kvar.")
