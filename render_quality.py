"""Sample protected luma after H.264 and retain the least damaged local encode."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Callable

import cv2 as cv
import numpy as np

from render_media import pipe


class LockedLuma:
    """Bounded samples in 8-bit TV-range Rec.709, one array per frame."""
    def __init__(self, width:int, height:int):
        self.w, self.h = width, height
        self.expected: list[tuple[np.ndarray, np.ndarray]] = []

    def observe(self, frame:np.ndarray, mask:np.ndarray):
        # At most 65,536 evenly spaced pixels from each mask, including small
        # objects which a fixed grid could miss. No raw clip is kept on disk.
        count = cv.countNonZero(mask)
        if not count:
            raise ValueError("Tom skyddsmask under kvalitetskontrollen.")
        step = max(1, math.ceil(count/65536))
        points = np.flatnonzero(mask)[::step].astype(np.int32)
        b,g,r = frame.reshape(-1,3)[points].astype(np.float32).T
        luma = np.rint(16+(219/255)*(.0722*b+.7152*g+.2126*r)).astype(np.int16)
        self.expected.append((points,luma))

    def scores(self, file:Path) -> list[float]:
        """Every output frame is decoded. Compare only the sampled pixels."""
        result = []
        size = self.w*self.h
        with pipe(["-threads", 3, "-i", file, "-an", "-vf", "extractplanes=y",
                   "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"]) as stream:
            for positions, values in self.expected:
                data = stream.read(size)
                if len(data) != size:
                    raise RuntimeError("Ofullständigt segment efter videokodningen.")
                coded = np.frombuffer(data,np.uint8)[positions]
                result.append(round(float(np.mean(np.abs(coded-values))), 4))
            if stream.read(1):
                raise RuntimeError("För många bilder i segmentet efter videokodningen.")
        return result


def retain_best(target:Path, limit:float, attempt:Callable[[Path,int],list[float]]) -> dict:
    """At most three total encodes. The first valid file survives a failed retry."""
    candidate = target.with_name("candidate.mp4")
    history = []
    best = None
    failed_retry = False
    for quantizer in (17,13,9):
        try:
            scores = attempt(candidate,quantizer)
        except RuntimeError:
            if best is None:
                raise
            failed_retry = True
            break
        score = max(scores)
        history.append(score)
        if best is None or score < best["score"]:
            candidate.replace(target)
            best = dict(score=score, quantizer=quantizer,
                        frames=[i for i,v in enumerate(scores) if v > limit])
        if score <= limit:
            break
    return dict(**best, attempts=history, retryFailed=failed_retry)


class QualitySummary:
    def __init__(self):
        self.locked = self.retries = self.total = 0
        self.worst = 0.
        self.findings = []

    def add(self, data:dict, start:int, cached:bool):
        if not data:
            return
        self.locked += 1
        self.worst = max(self.worst, data["score"])
        if not cached:
            self.retries += len(data["attempts"])-1+int(data["retryFailed"])
        if len(data["attempts"]) > 1 or data["frames"] or data["retryFailed"]:
            self.total += 1
            if len(self.findings) < 200:
                self.findings.append(dict(data,start=start,frames=[start+i for i in data["frames"]]))

    def metrics(self):
        return dict(lockedSegments=self.locked, qualityRetries=self.retries,
                    worstProtectedFrameLumaMAE=self.worst if self.locked else None,
                    qualityFindings=self.findings, qualityFindingsTotal=self.total)
