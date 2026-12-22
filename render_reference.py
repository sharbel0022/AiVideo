"""Transfer an approved, aligned garment guide over a local VACE sequence.

The guide contributes texture and structural detail only where a first-frame
correspondence remains credible. All sampling is from the unmodified keyframe.
A style photograph with different geometry must not be used as an aligned guide.
"""
from __future__ import annotations

import cv2 as cv
import numpy as np


def _bgr(image:np.ndarray) -> bool:
    return (isinstance(image,np.ndarray) and image.dtype==np.uint8
            and image.ndim==3 and image.shape[2]==3 and min(image.shape[:2])>=2)


def _blend(a:np.ndarray,b:np.ndarray,amount:np.ndarray) -> np.ndarray:
    return cv.blendLinear(a,b,1.-amount,amount)


def _map(image:np.ndarray,xy:np.ndarray) -> np.ndarray:
    return cv.remap(image,xy,None,cv.INTER_LINEAR,borderMode=cv.BORDER_CONSTANT)


class ReferenceLock:
    """One instance per continuous shot, in display order. BGR8 inputs and outputs.

    alpha is the final uint8 opacity after protection. The result is already
    composited against original. guide is a separately composited warped guide.
    """
    def __init__(self,reference:np.ndarray):
        if not _bgr(reference):
            raise ValueError("Referensen måste vara en BGR-bild med tre 8-bitarskanaler.")
        self.ref = reference.copy()
        self.guide = self.ref.copy()
        self.confidence = self.reference_weight = 0.
        self.h,self.w = reference.shape[:2]
        factor = min(1.,512/max(self.h,self.w))
        self.size = max(2,round(self.w*factor)),max(2,round(self.h*factor))
        self.scale = np.float32([self.w/self.size[0],self.h/self.size[1]])
        x,y = np.meshgrid(np.arange(self.size[0],dtype=np.float32),np.arange(self.size[1],dtype=np.float32))
        self.grid = np.stack((x,y),axis=2)
        self.base = None
        self.pose = np.eye(2,3,dtype=np.float32)
        # Reuse reference edges and local contrast. Flat regions are intentionally
        # dominated by the generative output, even for an exact match.
        sigma = max(1.,max(self.h,self.w)*.022)
        residual = cv.absdiff(reference,cv.GaussianBlur(reference,(0,0),sigma))
        energy = cv.GaussianBlur(residual.max(axis=2).astype(np.float32),(0,0),max(1.,sigma*.16))
        self.detail = .23+.69*np.clip((energy-2.)/20.,0.,1.)

    def _init_anchor(self,gray:np.ndarray,mask:np.ndarray):
        self.base = gray
        self.features = cv.goodFeaturesToTrack(gray,200,.006,4,mask=cv.dilate(mask,np.ones((5,5),np.uint8)))

    def _fit(self,image:np.ndarray,mask:np.ndarray):
        """Forward-back checked LK landmarks, then robust rotation/scale/translation."""
        if self.features is None or min(self.size)<16:
            return
        expected = cv.transform(self.features,self.pose)
        opts = dict(winSize=(21,21),maxLevel=3)
        motion,ok,err = cv.calcOpticalFlowPyrLK(self.base,image,self.features,expected,
                                                   flags=cv.OPTFLOW_USE_INITIAL_FLOW,**opts)
        back,reverse,_ = cv.calcOpticalFlowPyrLK(image,self.base,motion,None,**opts)
        x,y = np.rint(motion[:,0,:]).astype(np.int32).T
        near = cv.dilate(mask,np.ones((7,7),np.uint8))
        visible = near[np.clip(y,0,self.size[1]-1),np.clip(x,0,self.size[0]-1)]>0
        keep = ((ok[:,0]>0)&(reverse[:,0]>0)&(err[:,0]<32)&visible
                &(np.linalg.norm(back-self.features,axis=2)[:,0]<1.8))
        a,b = self.features[keep,0],motion[keep,0]
        if len(a)<2:
            return
        fit,inliers = cv.estimateAffinePartial2D(a,b,method=cv.RANSAC,ransacReprojThreshold=2.2,maxIters=400)
        if (fit is not None and np.isfinite(fit).all() and .3<np.linalg.det(fit[:,:2])<3.
                and inliers.mean()>.44):
            self.pose = fit.astype(np.float32)

    def _warp(self,gray:np.ndarray,mask:np.ndarray):
        """Backward residual flow for local folds. Reject occluded correspondences
        by forward-backward consistency, source intensity and original support."""
        self._fit(gray,mask)
        base = cv.warpAffine(self.base,self.pose,self.size,borderMode=cv.BORDER_REPLICATE)
        def flow(a,b):
            return cv.calcOpticalFlowFarneback(a,b,None,.5,3,17,3,5,1.2,0)
        backward = flow(gray,base)
        forward = flow(base,gray)
        # Large local flow under a poor match should not pull detail onto skin.
        residual = cv.GaussianBlur(backward,(0,0),1.2)
        target = self.grid+residual
        fb = np.linalg.norm(backward+_map(forward,target),axis=2)
        xy = cv.transform(target,cv.invertAffineTransform(self.pose))
        difference = cv.absdiff(gray,_map(self.base,xy)).astype(np.float32)
        consistency = np.exp(-((fb/2.5)**2+(difference/36.)**2))
        confidence = cv.GaussianBlur(consistency,(0,0),.85)
        if (self.w,self.h)!=self.size:
            offsets = cv.resize(xy-self.grid,(self.w,self.h),interpolation=cv.INTER_LINEAR)
            xy = offsets*self.scale
            xy[:,:,0] += np.arange(self.w,dtype=np.float32)[None,:]
            xy[:,:,1] += np.arange(self.h,dtype=np.float32)[:,None]
            confidence = cv.resize(confidence,(self.w,self.h))
        # Never sample guide detail from a region hidden on the approved frame.
        valid = _map(self.anchor_support,xy)
        confidence *= np.clip((valid-.3)/.65,0.,1.)
        return _map(self.ref,xy),_map(self.detail,xy),confidence

    def approved(self,original:np.ndarray,alpha:np.ndarray,generated:np.ndarray) -> np.ndarray:
        """Prefer the approved garment colour where tracking remains reliable.

        Both layers are already composited, including the protection mask. Where
        motion loses the anchor, both fall back to the local video generation.
        """
        # A large hue shift in the video prior is most visible at new folds
        # and occlusions. Match its diffuse colour to the first approved mask,
        # retaining local variation and highlights. Never sample protected skin.
        if self.base is None and _bgr(generated) and generated.shape==self.ref.shape and isinstance(alpha,np.ndarray) and alpha.shape==(self.h,self.w):
            area = alpha>192
            self.palette = np.median(self.ref[area],axis=0) if area.sum()>=64 else None
        if getattr(self,'palette',None) is not None and isinstance(alpha,np.ndarray) and alpha.shape==(self.h,self.w) and _bgr(generated) and generated.shape==self.ref.shape:
            core = alpha>192
            if core.sum()>=64:
                colour = np.median(generated[core],axis=0)
                drift = self.palette-colour
                strength = np.clip((np.max(np.abs(drift))-16.)/48.,0.,1.)
                if strength:
                    # Per-shot smoothing avoids a flash on window boundaries.
                    correction = .85*strength*drift
                    if hasattr(self,'correction'):
                        correction = .2*self.correction+.8*correction
                    self.correction = correction
                    generated = cv.add(generated,tuple(map(float,correction)))
        mixed = self.apply(original,alpha,generated)
        self.reference_weight = .86*self.confidence + .14*self.reference_weight
        return cv.addWeighted(self.guide,.86,mixed,.14,0)

    def apply(self,original:np.ndarray,alpha:np.ndarray,generated:np.ndarray) -> np.ndarray:
        if not all(_bgr(img) and img.shape==self.ref.shape for img in (original,generated)):
            raise ValueError("Referens, källbild och genererad bild måste ha samma bildmått och färgformat.")
        if not isinstance(alpha,np.ndarray) or alpha.dtype!=np.uint8 or alpha.shape!=(self.h,self.w):
            raise ValueError("Använd en gråskalemask i samma storlek som källbilden.")
        if not cv.countNonZero(alpha):
            self.confidence = self.reference_weight = 0.
            self.guide = original.copy()
            return self.guide.copy()
        gray = cv.resize(cv.cvtColor(original,cv.COLOR_BGR2GRAY),self.size,interpolation=cv.INTER_AREA)
        mask = cv.resize(alpha,self.size,interpolation=cv.INTER_NEAREST)
        opacity = alpha.astype(np.float32)/255
        if self.base is None:
            self._init_anchor(gray,mask)
            self.anchor_support = opacity.copy()
            warped,detail,confidence = self.ref,self.detail,np.ones_like(opacity)
        else:
            warped,detail,confidence = self._warp(gray,mask)
        weight = confidence*detail
        area = float(opacity.sum())
        self.confidence = float((opacity*confidence).sum())/area
        self.reference_weight = float((opacity*weight).sum())/area
        self.guide = _blend(original,_blend(generated,warped,confidence),opacity)
        result = _blend(original,_blend(generated,warped,weight),opacity)
        outside = alpha==0
        self.guide[outside] = original[outside]
        result[outside] = original[outside]
        return result
