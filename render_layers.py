"""Bounded local visual layers and frame-aligned wardrobe references."""
from __future__ import annotations

import bisect
from contextlib import ExitStack
from typing import Callable

import cv2 as cv
import numpy as np

from render_masks import Masks, _dye, garment_mask, number
from render_media import Library, Reader, resize
from render_reference import ReferenceLock


def linked_layers(shot: dict) -> list:
    """Only entries already registered in the shot may be sampled."""
    edit = shot.get("edit") or {}
    layers = edit.get("overlays", [])
    guides = edit.get("garmentGuides", [])
    if len(layers) > 4 or len(guides) > 8:
        raise ValueError("Använd högst fyra bildlager och åtta plaggreferenser per tagning.")
    ids = [row["assetId"] for row in [*layers, *guides]]
    if not set(ids).issubset(shot.get("referenceIds", [])):
        raise ValueError("Koppla alla plagg- och lagerbilder till tagningens referenser.")
    return ids


class Overlays:
    """Video stills and clips above the composition, below the identity lock."""
    def __init__(self, stack: ExitStack, rows: list, library: Library, dims: tuple[int,int], fps: int):
        self.layers = []
        w, h = dims
        for row in rows:
            x, y = round(number(row["x"], 0, 1)*w), round(number(row["y"], 0, 1)*h)
            width = max(1, round(number(row["width"], 1e-8, 1)*w))
            height = max(1, round(number(row["height"], 1e-8, 1)*h))
            alpha = number(row["opacity"], 0, 1)
            if x >= w or y >= h:
                raise ValueError("Flytta lagrets övre vänstra hörn innanför bildytan.")
            media = library.get(row["assetId"]).visual()
            reader = stack.enter_context(Reader(media, media.scaled(width, height, "cover"), fps))
            self.layers.append((x, y, width, height, alpha, reader))

    def apply(self, frame: np.ndarray, index: int) -> np.ndarray:
        if not self.layers:
            return frame
        result = frame.copy()
        for x, y, width, height, opacity, reader in self.layers:
            patch = resize(reader.at(index), width, height, "cover")
            region = result[y:y+height, x:x+width]
            visible = patch[:region.shape[0], :region.shape[1]]
            cv.addWeighted(region, 1-opacity, visible, opacity, 0, dst=region)
        return result


class GarmentGuides:
    """Anchor texture to shots independently of frame order and segment cache hits.

    At most two guides reside in memory. Motion and visibility are estimated
    independently from each bracket, then blended by time and confidence.
    """
    def __init__(self, shot: dict, library: Library, dims: tuple[int,int], fps: int,
                 masks: Masks, original_at: Callable[[int], np.ndarray]):
        self.edit = shot["edit"]
        guides = self.edit["garmentGuides"]
        self.refs = {row["frame"]: row["assetId"] for row in guides}
        self.frames = sorted(self.refs)
        if (len(self.frames) != len(guides) or self.frames[0] < 0
                or self.frames[-1] >= max(1, round(shot["duration"]*fps))):
            raise ValueError("Välj skilda referensrutor inom tagningen.")
        self.library, self.dims, self.fps = library, dims, fps
        self.original_at, self.masks = original_at, masks
        self.loaded: dict[int, ReferenceLock] = {}

    def _anchor(self, index: int) -> ReferenceLock:
        media = self.library.get(self.refs[index])
        if media.info["kind"] != "image":
            raise ValueError("Välj en redigerad stillbild i samma utsnitt för varje plaggreferens.")
        with Reader(media, self.dims, self.fps) as reader:
            ref = ReferenceLock(reader.at(0))
        source = self.original_at(index)
        alpha = garment_mask(self.masks.at(index), self.edit)
        if not cv.countNonZero(alpha):
            raise ValueError(f"Markera ett synligt plagg i referensruta {index}.")
        ref.apply(source, alpha, source)
        return ref

    def fabric(self, index: int, original: np.ndarray, masks: dict, generated: np.ndarray | None):
        i = bisect.bisect_left(self.frames, index)
        right = self.frames[min(i, len(self.frames)-1)]
        left = self.frames[max(0, i-1)] if index != right else right
        self.loaded = {k:v for k,v in self.loaded.items() if k in (left, right)}
        if generated is None:
            colour = self.edit.get("color")
            generated = _dye(original, colour) if colour else original
        alpha = garment_mask(masks, self.edit)
        if not cv.countNonZero(alpha):
            return generated

        def guided(key: int) -> np.ndarray:
            if key not in self.loaded:
                self.loaded[key] = self._anchor(key)
            ref = self.loaded[key]
            if key == index:
                return ref.ref
            # The actual alpha blend is performed once in compose(). This
            # binary support only tells the tracker where motion is visible.
            ref.pose = np.eye(2, 3, dtype=np.float32)
            ref.apply(original, cv.compare(alpha, 0, cv.CMP_GT), generated)
            return ref.guide

        a = guided(left)
        if left == right:
            return a
        t = (index-left)/(right-left)
        smooth = t*t*(3-2*t)
        return cv.addWeighted(a, 1-smooth, guided(right), smooth, 0)


class BackgroundMotion:
    """Match modest hand-held moves to a plate, with mild floor parallax.

    Measure relative to the first image, never accumulate estimated camera
    motion. Reject non-rigid fits, weak matches and jumps outside the plate.
    """
    def __init__(self, source:np.ndarray, exclude:np.ndarray):
        h,w = source.shape[:2]
        ratio = min(1.,640/max(w,h))
        self.size = max(1,round(w*ratio)),max(1,round(h*ratio))
        self.scale = np.float32([w/self.size[0],h/self.size[1]])
        self.anchor = self._gray(source)
        self.points = None
        if min(self.size)>=32:
            self.points = cv.goodFeaturesToTrack(self.anchor,320,.012,6,mask=self._eligible(exclude))

    def _gray(self, image):
        return cv.resize(cv.cvtColor(image,cv.COLOR_BGR2GRAY),self.size,interpolation=cv.INTER_AREA)

    def _eligible(self, exclude):
        mask = cv.resize(exclude,self.size,interpolation=cv.INTER_NEAREST)
        return cv.bitwise_not(cv.dilate(mask,np.ones((11,11),np.uint8)))

    def apply(self, source:np.ndarray, exclude:np.ndarray, plate:np.ndarray) -> np.ndarray:
        if self.points is None or len(self.points)<10:
            return plate
        current = self._gray(source)
        if np.array_equal(self.anchor,current):
            return plate
        opts = dict(winSize=(21,21),maxLevel=3)
        dest,ok,err = cv.calcOpticalFlowPyrLK(self.anchor,current,self.points,None,**opts)
        back,valid,_ = cv.calcOpticalFlowPyrLK(current,self.anchor,dest,None,**opts)
        w,h = self.size
        x,y = np.rint(dest[:,0]).astype(np.int32).T
        visible = self._eligible(exclude)[np.clip(y,0,h-1),np.clip(x,0,w-1)]>0
        keep = (visible & (x>=0) & (x<w) & (y>=0) & (y<h) & (ok[:,0]>0) &
                (valid[:,0]>0) & (err[:,0]<24) & (np.linalg.norm(back-self.points,axis=2)[:,0]<1.4))
        if keep.sum()<10:
            return plate
        a,b = self.points[keep,0]*self.scale,dest[keep,0]*self.scale
        transform,inliers = cv.estimateAffinePartial2D(
            a,b,method=cv.RANSAC,ransacReprojThreshold=2*max(self.scale),maxIters=500)
        if (transform is None or not np.isfinite(transform).all() or inliers.mean()<.65
                or not .9<np.linalg.det(transform[:,:2])<1.12 or abs(transform[0,1])>.10):
            return plate
        height,width = plate.shape[:2]
        center = np.array([width/2,height/2])
        distance = transform @ np.r_[center,1] - center
        if (np.max(np.abs(distance)/[width,height])>.095
                or np.median(np.linalg.norm((a-b)[inliers[:,0]>0],axis=1))<.8):
            return plate
        far = cv.warpAffine(plate,transform,(width,height),borderMode=cv.BORDER_REFLECT_101)
        # Only the horizontal component contributes to the depth suggestion.
        # Increasing the shift towards the bottom preserves a continuous floor.
        floor = round(.62*height)
        extra = np.clip(distance[0]*.15,-.015*width,.015*width)
        if abs(extra)<.25:
            return far
        slope = extra/(height-floor)
        near = transform.copy()
        near[0] += slope*near[1]
        near[0,2] -= slope*floor
        near[1,2] -= floor
        far[floor:] = cv.warpAffine(plate,near,(width,height-floor),borderMode=cv.BORDER_REFLECT_101)
        return far
