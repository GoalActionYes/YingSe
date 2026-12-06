"""Prepared fixed mapping for certified same-frame references, not a model."""
import numpy as np
from reference_color_app.adjustments import is_neutral, normalize, transform
from reference_color_app.contracts import Mapping
from reference_color_app.lut import apply_mapping, cube_text, _strength
from spatial_render import finish_spatial, validate_rgb


class PreparedAligned:
    def __init__(self, engine, grid, diagnostics, mapping):
        self.engine, self.grid, self.diagnostics, self.mapping = engine, grid, diagnostics, mapping

    def apply(self, rgb, strength=1., chunk_rows=128):
        validate_rgb(rgb)
        strength=float(_strength(strength))
        if type(chunk_rows)!=int or chunk_rows<1:
            raise ValueError('Positive integer band height required')
        if strength==0:return rgb.copy()
        return finish_spatial(rgb,apply_mapping(rgb,self.mapping,1),strength)


def aligned_cube_text(mapping, strength, adjustments=None):
    strength = float(_strength(strength))
    settings = normalize(adjustments)
    if strength == 1 and is_neutral(settings):
        return cube_text(mapping, 1)
    axis = np.linspace(0, 1, 64, dtype=np.float32)
    original = np.stack(np.meshgrid(axis, axis, axis, indexing='ij'), axis=-1)
    graded = transform(original * (1 - strength) + mapping.layers[1] * strength, settings)
    return cube_text(Mapping(np.stack([graded, graded]), {}), 1)
