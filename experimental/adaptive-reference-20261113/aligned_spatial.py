"""Prepared fixed mapping for certified same-frame references, not a model."""
import numpy as np
from reference_color_app.adjustments import is_neutral, normalize, transform
from reference_color_app.contracts import Mapping
from reference_color_app.lut import apply_mapping, cube_text, _sample, _strength
from spatial_render import finish_spatial, validate_rgb


CUBE_COLOR_SPACES = {'srgb': 'sRGB SDR', 'rec709-gamma24': 'Rec.709 Gamma 2.4 SDR'}


def cube_encoding_for(kind, encoding=None):
    if encoding is None:
        return 'srgb'
    if kind != 'cube' or not isinstance(encoding, str) or encoding not in CUBE_COLOR_SPACES:
        raise ValueError('色表编码必须用于 CUBE，可选 sRGB 或 Rec.709 Gamma 2.4。')
    return encoding


def linear_to_srgb(linear):
    return np.where(linear <= .0031308, linear * 12.92, 1.055 * linear**(1/2.4) - .055)


def srgb_to_linear(srgb):
    srgb = np.clip(srgb, 0, 1)
    return np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055)**2.4)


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


def aligned_cube_text(mapping, strength, adjustments=None, *, encoding=None):
    encoding = cube_encoding_for('cube', encoding)
    strength = float(_strength(strength))
    settings = normalize(adjustments)
    full = strength == 1 and is_neutral(settings)
    if full and encoding == 'srgb':
        return cube_text(mapping, 1)
    axis = np.linspace(0, 1, 64, dtype=np.float32)
    original = np.stack(np.meshgrid(axis, axis, axis, indexing='ij'), axis=-1)
    graded = mapping.layers[1] if full else transform(original * (1 - strength) + mapping.layers[1] * strength, settings)
    if encoding == 'rec709-gamma24':
        # Re-express the baked sRGB mapping in the display-referred Gamma 2.4 domain.
        srgb = linear_to_srgb(original.astype(np.float64)**2.4)
        graded = srgb_to_linear(_sample(graded, srgb))**(1/2.4)
    text = cube_text(Mapping(np.stack([graded, graded]), {}), 1)
    if encoding == 'rec709-gamma24':
        return text.replace('TITLE "Reference Color"', 'TITLE "Reference Color - Rec.709 Gamma 2.4"', 1)
    return text
