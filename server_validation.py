"""Server-side data boundaries for project files, jobs and local media references."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_FILE = Path(__file__).with_name("project.schema.json")
SCHEMA = json.loads(SCHEMA_FILE.read_text(encoding="utf-8-sig"))
SCHEMA["$defs"]["id"]["pattern"] = r"^[A-Za-z0-9_-]{1,80}\Z"
PROJECT = Draft202012Validator(SCHEMA)
SHOT = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/shot"})
IDENTIFIER = re.compile(SCHEMA["$defs"]["id"]["pattern"])
STUDIO_SECONDS = 14400
MAX_JSON = 20 * 1024**2
ID = SCHEMA["$defs"]["id"]
OPTIONAL_ID = {"anyOf": [ID, {"type": "null"}]}
SEED = SCHEMA["$defs"]["shot"]["properties"]["seed"]
FPS = SCHEMA["properties"]["fps"]
TEXT = {"type": "string", "maxLength": 16000, "pattern": r"\S"}
SIZE = {"type": "integer", "minimum": 16, "maximum": 8192, "multipleOf": 2}
SECONDS = {"type": "number", "exclusiveMinimum": 0, "maximum": STUDIO_SECONDS}
FRAME = {"type": "integer", "minimum": 0, "maximum": 432000}
OBJECT = {"type": "object"}


def parameters(fields, required=None):
    return Draft202012Validator({"type": "object", "properties": fields,
                                 "required": list(fields) if required is None else required,
                                 "additionalProperties": False})


OUTPUT = parameters({"project": OBJECT, "width": SIZE, "height": SIZE,
                     "fit": {"enum": ["cover", "contain", "stretch"]},
                     "burn": {"type": "boolean"}, "seconds": SECONDS},
                    ["project", "width", "height", "fit", "burn"])
TRACK = parameters({"shot": OBJECT, "fps": FPS, "from": FRAME, "to": FRAME})
GENERATE = parameters({"prompt": TEXT, "seed": SEED, "assetId": OPTIONAL_ID}, ["prompt", "seed"])
RANGE_FIELDS = {"assetId": ID, "sourceIn": {"type": "number", "minimum": 0, "maximum": STUDIO_SECONDS},
                "seconds": SECONDS}
JOBS = {
    "analyze": parameters(RANGE_FIELDS, ["assetId"]),
    "inspect": parameters({**RANGE_FIELDS, "referenceId": ID}, ["assetId", "referenceId"]),
    "direct": parameters({"provider": {"enum": ["offline", "codex", "api"]}, "prompt": TEXT,
                          "projectId": ID, "assetId": ID, "analysisId": ID,
                          "approved": {"type": "boolean"}, "review": {"type": "boolean"},
                          "maxUsd": {"type": "number", "minimum": 0, "maximum": 1000000}},
                         ["provider", "prompt", "projectId", "approved"]),
    "codex_image": parameters({"approved": {"const": True}, "selfTest": {"type": "boolean"},
                               "prompt": TEXT}, ["approved"]),
    "export": OUTPUT, "preview": OUTPUT, "track": TRACK, "sam": TRACK,
    "story": parameters({"text": TEXT, "language": SCHEMA["properties"]["language"],
                         "duration": SECONDS, "project": OBJECT, "shotId": OPTIONAL_ID},
                        ["text", "language", "duration"]),
    "tts": parameters({"text": TEXT}),
    "asr": parameters({"assetId": ID}),
    "image": GENERATE, "t2v": GENERATE, "i2v": GENERATE,
    "vace": parameters({"shot": OBJECT, "fps": FPS, "prompt": TEXT, "seed": SEED,
                        "referenceId": OPTIONAL_ID, "seconds": SECONDS},
                       ["shot", "fps", "prompt", "seed"]),
    "repair": parameters({"modelId": {"enum": ["A", "B", "C", "D", "E1", "E2", "F", "G"]}})
}


def check_schema(validator, data):
    error = next(validator.iter_errors(data), None)
    if error is not None:
        field = ".".join(map(str, error.absolute_path)) or "dokument"
        if error.validator == "required":
            missing = [key for key in error.validator_value if key not in error.instance]
            raise ValueError(f"{field} saknar fältet {missing[0]}.")
        if error.validator == "additionalProperties":
            raise ValueError(f"Okänt fält i {field}. Använd projektformat version 1.")
        raise ValueError(f"Ogiltigt värde i {field}. Kontrollera format och intervall.")


def shot_references(shot):
    edit = shot.get("edit", {})
    ids = {shot["sourceAssetId"], edit.get("backgroundId"), edit.get("garmentId"), *shot["referenceIds"]}
    return {i for i in ids if i}


def references(project):
    refs = {t["assetId"] for t in project.get("audio", [])}
    for shot in project["shots"]:
        refs.update(shot_references(shot))
    return refs


def placeholders(project, assets):
    missing = sorted(references(project) - set(assets))
    if missing:
        project["missingAssets"] = missing
    else:
        project.pop("missingAssets", None)
    return project


def project_data(data, *, imported=False):
    """External imports always become a new project; linked resources remain IDs."""
    if not isinstance(data, dict):
        raise ValueError("Projektet måste vara ett JSON-objekt.")
    project = data.copy()
    if imported:
        project.pop("_assets", None)
    project.pop("missingAssets", None)
    # Reject NaN, infinities, nulls in strings used as parameters and invalid Unicode.
    try:
        dumped = json.dumps(project, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (ValueError, UnicodeError) as e:
        raise ValueError("Kontrollera projektets tal och textkodning.") from e
    if len(dumped) > MAX_JSON or b"\\u0000" in dumped:
        raise ValueError("Projektet är för stort eller innehåller ogiltiga tecken.")
    check_schema(PROJECT, project)
    shots = project["shots"]
    if len({s["id"] for s in shots}) != len(shots):
        raise ValueError("Varje tagning måste ha ett unikt id.")
    duration = sum(s["duration"] for s in shots)
    if duration > STUDIO_SECONDS:
        raise ValueError("Projektets sammanlagda längd får vara högst fyra timmar.")
    if any(c["end"] <= c["start"] for c in project.get("captions", [])):
        raise ValueError("En undertext måste sluta efter sin starttid.")
    if any(a["start"] + a["duration"] > STUDIO_SECONDS for a in project.get("audio", [])):
        raise ValueError("Ett ljudspår fortsätter efter fyra timmar.")
    if imported:
        project["projectId"] = uuid.uuid4().hex
    return project


def validate_job(data, assets):
    kind, params = data.get("kind"), data.get("params")
    if set(data) != {"kind", "params"} or not isinstance(kind, str) or kind not in JOBS:
        raise ValueError("Välj en stödd jobbtyp och ange dess parametrar.")
    check_schema(JOBS[kind], params)
    if kind == "direct":
        if ("assetId" in params) != ("analysisId" in params):
            raise ValueError("Granska en färdig kontaktkarta för valt klipp först.")
        if params["provider"] != "offline" and params["approved"] is not True:
            raise ValueError("Godkänn den här överföringen först.")
        if params["provider"] == "api" and not params.get("maxUsd"):
            raise ValueError("Ange en kostnadsgräns för körningen.")
    if kind == "codex_image" and bool(params.get("selfTest")) == bool(params.get("prompt")):
        raise ValueError("Välj antingen bildprov eller en egen beskrivning.")
    refs = set()
    if "project" in params:
        p = params["project"] = project_data(params["project"])
        if kind in {"preview", "export"}:
            if not p["shots"] or any(not s["sourceAssetId"] for s in p["shots"]):
                raise ValueError("Välj en bild eller film för varje tagning före export.")
            if params["width"] * params["height"] > 16_777_216:
                raise ValueError("Välj en mindre bildstorlek.")
            refs.update(references(p))
    if kind == "story" and params.get("shotId"):
        shot = next((s for s in params.get("project", {}).get("shots", []) if s["id"] == params["shotId"]), None)
        if not shot or shot.get("locked"):
            raise ValueError("Välj en befintlig, olåst tagning.")
    if "shot" in params:
        shot = params["shot"]
        check_schema(SHOT, shot)
        if not shot["sourceAssetId"]:
            raise ValueError("Koppla en källfilm till tagningen.")
        refs.update(shot_references(shot))
        if kind in {"sam","track"}:
            if max(params["from"], params["to"]) > round(params["fps"] * shot["duration"]):
                raise ValueError("Spårningsområdet ligger utanför tagningen.")
    if kind == "i2v" and not params.get("assetId"):
        raise ValueError("Bild till video kräver en referensbild.")
    refs.update(params[key] for key in ("assetId", "referenceId") if params.get(key))
    missing = refs - set(assets)
    if missing:
        raise ValueError("Återanslut saknade medier före körning. ID " + ", ".join(sorted(missing)[:3]))
    return kind, params
