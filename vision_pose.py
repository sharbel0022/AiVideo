"""Optional, local-only landmark models from OpenCV Zoo. See docs/QUALITY_CONTROL.md."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import cv2 as cv
import numpy as np

from render_media import HOME

MODELS = {
    "face_detection_yunet_2026may.onnx": "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0",
    "person_detection_mediapipe_2023mar.onnx": "47fd5599d6fa17608f03e0eb0ae230baa6e597d7e8a2c8199fe00abea55a701f",
    "pose_estimation_mediapipe_2023mar.onnx": "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f",
}


def _model(name: str) -> Path:
    folder = Path(os.getenv("FILMSTUDIO_VISION_MODELS") or HOME / "models")
    path = folder / name
    if "yunet" in name and os.getenv("FILMSTUDIO_YUNET"):
        path = Path(os.environ["FILMSTUDIO_YUNET"])
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != MODELS[name]:
            raise ValueError(f"Fel kontrollsumma för {name}.")
    return path


class Faces:
    def __init__(self):
        self.net = _session(_model("face_detection_yunet_2026may.onnx"))

    def detect(self, frame: np.ndarray) -> list[dict]:
        h, w = frame.shape[:2]
        image = cv.copyMakeBorder(frame, 0, -h % 32, 0, -w % 32, cv.BORDER_CONSTANT)
        names = [name for step in (8, 16, 32) for name in (f"cls_{step}", f"obj_{step}", f"bbox_{step}")]
        arrays = self.net.run(names, {"input": image.transpose(2, 0, 1)[None].astype(np.float32)})
        # Decode YuNet grid offsets in original pixels before suppression.
        boxes, scores = [], []
        for i, step in enumerate((8, 16, 32)):
            classes, objects, offsets = arrays[3*i:3*i+3]
            confidence = np.sqrt(np.clip(classes * objects, 0, 1)).reshape(-1)
            for idx in np.flatnonzero(confidence >= .75):
                row, col = divmod(int(idx), image.shape[1] // step)
                xy = (offsets[0, idx, :2] + [col, row]) * step
                wh = np.exp(offsets[0, idx, 2:]) * step
                boxes.append([*(xy - wh / 2), *wh])
                scores.append(float(confidence[idx]))
        result = []
        for i in cv.dnn.NMSBoxes(boxes, scores, .75, .3)[:8]:
            x, y, width, height = boxes[i]
            box = np.clip([x / w, y / h, (x + width) / w, (y + height) / h], 0, 1)
            result.append(dict(box=box.round(6).tolist(), score=round(scores[i], 4)))
        return result


def _session(path: Path):
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def _sigmoid(values: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-np.clip(values, -50, 50)))


class Pose:
    """Top person only. Coordinates relative to the upright image, possibly offscreen."""
    def __init__(self):
        person = _model("person_detection_mediapipe_2023mar.onnx")
        landmark = _model("pose_estimation_mediapipe_2023mar.onnx")
        self.person = _session(person)
        self.landmark = _session(landmark)
        self.mask: np.ndarray | None = None
        self.anchors = np.array([
            ((x + .5) * 224 / cells, (y + .5) * 224 / cells)
            for cells, count in ((28, 2), (14, 2), (7, 6))
            for y in range(cells) for x in range(cells) for _ in range(count)
        ], np.float32)

    def detect(self, frame: np.ndarray, *, mask: bool = True) -> np.ndarray | None:
        """Return MediaPipe 33x4 [x, y, visibility, presence] or None. No interpolation."""
        self.mask = None
        height, width = frame.shape[:2]
        scale = 224 / max(width, height)
        offset = (224 - scale * np.array([width, height])) / 2
        mat = np.float32([[scale, 0, offset[0]], [0, scale, offset[1]]])
        square = cv.warpAffine(frame, mat, (224, 224), borderValue=(127, 127, 127))
        tensor = ((square[:, :, ::-1].astype(np.float32) - 127.5) / 127.5).transpose(2, 0, 1)
        scores, boxes = self.person.run(["Identity_1:0", "Identity:0"], {"input_1:0": tensor[None]})
        index = int(np.argmax(scores))
        if scores[0, index, 0] < 0:  # logits, probability below 0.5
            return None
        # The top anchor predicts the hip centre and a point above the head.
        points = boxes[0, index, 4:8].reshape(2, 2) + self.anchors[index]
        centre, top = (points - offset) / scale
        dx, dy = top - centre
        if np.hypot(dx, dy) < 4:
            return None
        # Inverse affine maps an upright 256-square into source coordinates.
        axes = np.array([[-dy, -dx], [dx, -dy]], np.float32) / 128
        to_frame = np.column_stack((axes, centre - axes.sum(axis=1) * 128))
        crop = cv.warpAffine(frame, to_frame, (256, 256), flags=cv.INTER_LINEAR | cv.WARP_INVERSE_MAP)
        pixels = crop[None, :, :, ::-1].astype(np.float32) / 255
        coords, confidence, logits = self.landmark.run(
            ["Identity", "Identity_1", "Identity_2"], {"input_1": pixels})
        if confidence.item() < .5:
            return None
        if mask:
            probability = _sigmoid(logits[0, :, :, 0])
            self.mask = cv.warpAffine((probability * 255).astype(np.uint8), to_frame, (width, height))
        joints = coords.reshape(-1, 5)[:33]
        xy = (joints[:, :2] @ axes.T + to_frame[:, 2]) / [width, height]
        return np.column_stack((xy, _sigmoid(joints[:, 3:5])))


REVISION = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
# Size and checksum are pinned independently of the serving endpoint.
FILES = (
    ("face_detection_yunet_2026may.onnx", 229738, "YuNet-LICENSE.txt", 1085,
     "c83b8120c50ccbd4c4f96edf53141bdd566ebb8f8e9227e415326aa1b1aba958"),
    ("person_detection_mediapipe_2023mar.onnx", 11990159, "person_detection_mediapipe-LICENSE.txt", 11358,
     "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    ("pose_estimation_mediapipe_2023mar.onnx", 5557238, "pose_estimation_mediapipe-LICENSE.txt", 11357,
     "58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd"),
)


def ensure_models(install: bool = False):
    """Only setup, repair and explicit installation can download missing weights."""
    from packages import check, download
    if install and os.getenv("FILMSTUDIO_OFFLINE") == "1":
        raise ValueError("Ingen nedladdning i offlineläget. Använd --verify.")
    folder = Path(os.getenv("FILMSTUDIO_VISION_MODELS") or HOME / "models")
    for model, size, license_file, length, digest in FILES:
        ref = f"opencv/opencv_zoo/{REVISION}/models/{model.rsplit('_', 1)[0]}"
        items = [
            (license_file, length, digest, f"https://raw.githubusercontent.com/{ref}/LICENSE"),
            (model, size, MODELS[model], f"https://media.githubusercontent.com/media/{ref}/{model}"),
        ]
        for name, n, sha, url in items:
            record = dict(url=url, size=n, sha256=sha)
            target = folder / name
            if check(target, record):
                continue
            if not install:
                raise ValueError(f"Saknas eller fel kontrollsumma för {name}.")
            (HOME / "logs").mkdir(exist_ok=True, parents=True)
            download(record, target)
    image = np.zeros((320, 192, 3), np.uint8)
    Faces().detect(image)
    Pose().detect(image)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Lokala CPU-modeller för person, pose och ansikte")
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--install-models", action="store_true", help="Hämta saknade filer från OpenCV Zoo")
    actions.add_argument("--verify", action="store_true", help="Kontrollera lokala filer utan nätåtkomst")
    options = parser.parse_args()
    try:
        ensure_models(options.install_models)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")
    print("Vikter och licenser verifierade. CPU-prov på tom bild klart.")
