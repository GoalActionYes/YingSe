"""Frozen inference with one reference. Only accepts a local weights artifact."""
import numpy as np

from .clipped_cast import estimate_cast, apply_cast
from .tone_response import Response, adjust_key, apply_curve

CHECKSUM = 'c0b9b7fdf057702b10c53a1fe0b4844736113fe4676dcebce0fbf7e725455cc2'
CENTER = .42156450980392157
SPREAD = .10479549019607842


def prepare(model, reference):
    offset, evidence = estimate_cast(reference)
    if offset is not None:
        return dict(method='cast',shift=offset.tolist(),evidence=evidence)
    curve, shift = adjust_key(reference, model.curve(reference), CENTER, SPREAD)
    return dict(method='curve',correction=shift,knots=curve.tolist())


def apply(image, key):
    if key['method']=='cast':
        return apply_cast(image, np.array(key['shift'],dtype=np.int16))
    return apply_curve(image,np.asarray(key['knots'],dtype=np.float32))


def load_model(path):
    return Response(path, CHECKSUM)
