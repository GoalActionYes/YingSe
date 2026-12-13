"""Infer an additive cast only from compatible clipped white and adjacent tone ramps.

The observation is ambiguous under arbitrary camera processing. Absence of a
certificate is a normal result. No ID, face, region, target or palette input.
"""
import numpy as np


def estimate_cast(reference, *, joint=True):
    """Return integer RGB8 offsets plus evidence, or a reason for abstaining."""
    if not isinstance(reference, np.ndarray) or reference.dtype != np.uint8 or (
            reference.ndim != 3 or reference.shape[2] != 3):
        raise ValueError('Expected an RGB8 reference')
    h, w = reference.shape[:2]
    if min(h, w) < 48:
        return None, 'insufficient area'
    # Bound allocation on very large photographs without interpolating codes.
    stride = max(1, int(np.ceil(np.sqrt(h*w / 1_500_000))))
    x = reference[::stride,::stride].reshape(-1,3)
    top = x.max(axis=0).astype(np.int16)
    clipped = top==255
    if not clipped.any() or not 6 <= 255-int(top.min()) <= 48:
        return None, 'no displaced ceiling'
    matches = int(np.all(x==top,axis=1).sum())
    if matches < max(24,len(x)//2000):
        return None, 'no shared plateau'
    # Shoulder pixels strictly below ALL channel limits must agree on the
    # inter-channel distances over several brightness ranges.
    margin = np.min(top-x,axis=1)
    shoulder = (margin>=3)&(margin<51)
    if joint:
        # A single saturated channel on a colored object is not a white ramp.
        shoulder &= np.max(top-x,axis=1)<=64
    pixels = x[shoulder].astype(np.int16)
    if len(pixels) < 60:
        return None, 'clipping without ramp'
    anchor = int(top.argmin())
    depth = np.min(top-pixels,axis=1)
    # The lowest peak indicates an uncensored negative translation of 255.
    relative = pixels-pixels[:,[anchor]]+(top[anchor]-255)
    evidence = []
    for a,b in [(3,19),(19,35),(35,51)]:
        z = relative[(depth>=a)&(depth<b)]
        if len(z) < 12:
            continue
        median = np.median(z,axis=0)
        if (np.median(np.abs(z-median),axis=0)>5).any():
            continue
        evidence.append(median)
    if len(evidence)<2 or np.max(np.ptp(evidence,axis=0))>5:
        return None, 'inconsistent highlight ramp'
    inferred = np.median(evidence,axis=0)
    observed = top-255
    if np.max(np.abs(inferred[~clipped]-observed[~clipped]))>6 or (
            inferred[clipped].min() < -6 or inferred[clipped].max() > 48):
        return None, 'ramp contradicts saturation'
    shift = np.where(clipped,np.maximum(0,inferred),observed)
    if abs(shift.mean())>12:
        return None, 'exposure or rolloff ambiguity'
    return np.rint(shift).astype(np.int16), dict(ceiling=top.tolist(),count=matches,
                                                ramps=np.asarray(evidence).tolist())


def apply_cast(rgb, shift):
    if np.shape(shift)!=(3,) or np.max(np.abs(shift))>48:
        raise ValueError('Invalid cast')
    return (rgb.astype(np.int16)+shift).clip(0,255).astype(np.uint8)
