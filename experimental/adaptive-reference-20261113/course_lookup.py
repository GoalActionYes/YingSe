"""Fast, byte-exact reuse of a fixed 64^3 LUT across an RGB8 clip.

Only aligned mappings and single estimated reference curves are eligible. The temporary 48 MiB lookup is the complete
set of responses to RGB8 triplets for this particular LUT, not a portable CUBE.
"""
from functools import lru_cache
import hashlib
import json
import threading
import torch
import numpy as np

from aligned_spatial import PreparedAligned
from reference_color_app import pipeline
from reference_color_app.adjustments import is_neutral, normalize
from reference_color_app.lut import _strength
from spatial_render import finish_spatial, validate_rgb

MIN_PIXELS = 12_000_000


@lru_cache(maxsize=8)
def _byte_mix(strength):
    """Original RGB8 rounding for all 256 x 256 pairs at this exact strength."""
    v = np.arange(256, dtype=np.uint8)
    a = np.broadcast_to(v[:, None, None], (256, 256, 3))
    b = np.broadcast_to(v[None, :, None], (256, 256, 3))
    table = finish_spatial(a, b, strength)[:, :, 0].copy()
    table.setflags(write=False)
    return table


def finish_neutral_video(rgb, graded, strength, adjustments):
    """Course video only. Manual edits retain the unrounded floating-point mix."""
    validate_rgb(rgb)
    validate_rgb(graded)
    if rgb.shape != graded.shape:
        raise ValueError("Grade dimensions changed")
    strength = float(_strength(strength))
    if not is_neutral(normalize(adjustments)):
        return finish_spatial(rgb, graded, strength, adjustments)
    if strength in (0., 1.):
        return (graded if strength else rgb).copy()
    return _byte_mix(strength)[rgb, graded]


def compile_table(cube):
    """Accumulate all eight corners in the same order as lut._sample."""
    if cube.shape != (64, 64, 64, 3) or cube.dtype != np.float32 or not np.isfinite(cube).all():
        raise ValueError("Invalid fixed grid")
    x = np.arange(256, dtype=np.float32) / np.float32(255) * np.float32(63)
    lo = np.floor(x).astype(np.int32)
    indices = (lo, np.minimum(lo+1, 63))
    f = x-lo.astype(np.float32)
    weights = (1-f, f)
    table = np.empty((256, 256, 256, 3), dtype=np.uint8)
    for start in range(0, 256, 8):
        block = slice(start, start+8)
        total = np.zeros((8, 256, 256, 3), dtype=np.float32)
        for red in (0, 1):
            for green in (0, 1):
                rg = weights[red][block, None] * weights[green][None, :]
                for blue in (0, 1):
                    weights3 = rg[..., None] * weights[blue][None, None, :]
                    values = cube[indices[red][block, None, None],
                                  indices[green][None, :, None], indices[blue][None, None, :]]
                    np.multiply(values, weights3[..., None], out=values)
                    total += values
        table[block] = np.rint(total.clip(0., 1.) * np.float32(255)).astype(np.uint8)
    table.setflags(write=False)
    return table.reshape(-1, 3)


def compile_accelerated(cube, device):
    """GPU version of the same eight-term sum. Keep multiplies separate for exact rounding."""
    x = np.arange(256, dtype=np.float32) / np.float32(255) * np.float32(63)
    lo = np.floor(x).astype(np.int64)
    indices = torch.from_numpy(np.stack([lo, np.minimum(lo+1, 63)])).to(device)
    f = x-lo.astype(np.float32)
    weights = torch.from_numpy(np.stack([1-f, f])).to(device)
    lut = torch.from_numpy(cube.copy()).to(device)
    table = np.empty((256, 256, 256, 3), dtype=np.uint8)
    with torch.inference_mode():
        for start in range(0, 256, 8):
            block = slice(start, start+8)
            total = torch.zeros((8, 256, 256, 3), device=device, dtype=torch.float32)
            for red in (0, 1):
                for green in (0, 1):
                    rg = weights[red, block, None] * weights[green, None, :]
                    for blue in (0, 1):
                        w = rg[..., None] * weights[blue, None, None, :]
                        values = lut[indices[red, block, None, None], indices[green, None, :, None],
                                     indices[blue, None, None, :]]
                        total.add_(values.mul_(w[..., None]))
            table[block] = total.clamp_(0, 1).mul_(255).round_().byte().cpu().numpy()
    table.setflags(write=False)
    return table.reshape(-1, 3)


def compile_curve(selected):
    """Evaluate the frozen RGB8 response itself. Never use an approximated cube for export."""
    table = np.empty((256**3, 3), dtype=np.uint8)
    b = np.arange(256, dtype=np.uint8)
    rgb = np.empty((256, 256, 3), dtype=np.uint8)
    rgb[:, :, 1] = b[:, None]
    rgb[:, :, 2] = b[None, :]
    for red in range(256):
        rgb[:, :, 0] = red
        table[red*65536:(red+1)*65536] = selected.apply(rgb, 1.).reshape(-1, 3)
    table.setflags(write=False)
    return table


class PreparedLookup(PreparedAligned):
    lookup_mode = "Exact RGB8 precomputed from fixed LUT"

    def __init__(self, selected, table):
        super().__init__(selected.engine, selected.grid, selected.diagnostics, selected.mapping)
        self.table = table
        self.device = getattr(selected.engine, "device", None)
        self.accelerate = getattr(self.device, "type", "") == "cuda"
        self.gpu_table = None
        self.lookup_device = "cpu"
        if selected.diagnostics.get("estimated_curve"):
            self.lookup_mode = "Exact RGB8 precomputed from estimated reference curve"

    @torch.inference_mode()
    def _gather(self, rgb, chunk_rows):
        if self.gpu_table is None:
            self.gpu_table = torch.from_numpy(self.table.copy()).to(self.device)
        # Keep transient index storage bounded for wide and high-resolution media.
        rows = min(chunk_rows, max(1, 2_200_000 // rgb.shape[1]))
        output = None if rows >= len(rgb) else np.empty_like(rgb)
        for start in range(0, len(rgb), rows):
            band = np.ascontiguousarray(rgb[start:start+rows])
            if not band.flags.writeable:
                band = band.copy()
            x = torch.from_numpy(band).to(self.device)
            index = x[..., 0].int()
            index.mul_(256).add_(x[..., 1]).mul_(256).add_(x[..., 2])
            result = self.gpu_table[index].cpu().numpy()
            if output is None:
                return result
            output[start:start+rows] = result
        return output

    def apply(self, rgb, strength=1., chunk_rows=1080):
        validate_rgb(rgb)
        strength = float(_strength(strength))
        if type(chunk_rows) is not int or chunk_rows < 1:
            raise ValueError("Positive integer band height required")
        if strength == 0:
            return rgb.copy()
        if self.accelerate:
            try:
                output = self._gather(rgb, chunk_rows)
                self.lookup_device = "cuda"
                return output if strength == 1 else finish_spatial(rgb, output, strength)
            except (torch.cuda.OutOfMemoryError, MemoryError):
                self.gpu_table = None
                self.accelerate = False
                self.lookup_device = "cpu after memory fallback"
        output = np.empty_like(rgb)
        chunk_rows = min(chunk_rows, 256)
        for start in range(0, len(rgb), chunk_rows):
            block = rgb[start:start+chunk_rows]
            index = block[..., 0].astype(np.int32)
            index <<= 8
            index |= block[..., 1]
            index <<= 8
            index |= block[..., 2]
            np.take(self.table, index, axis=0, out=output[start:start+chunk_rows], mode="clip")
        return output if strength == 1 else finish_spatial(rgb, output, strength)


class VideoLookup:
    def __init__(self):
        self.lock = threading.Lock()
        self.cached = None

    def get(self, selected, pixels):
        curve = (isinstance(selected, PreparedAligned) and selected.diagnostics.get("estimated_curve")
                 and getattr(selected, "key", {}).get("method") == "curve")
        if curve:
            key = "curve:" + hashlib.sha256(json.dumps(selected.key, sort_keys=True).encode()).hexdigest()
        elif type(selected) is PreparedAligned:
            key = pipeline.layer_sha256(selected.mapping.layers)
        else:
            return selected
        with self.lock:
            if self.cached is not None and self.cached[0] == key:
                return PreparedLookup(selected, self.cached[1])
            if pixels < (3 * MIN_PIXELS if curve else MIN_PIXELS):
                return selected
            try:
                device = selected.engine.device
                if curve:
                    table = compile_curve(selected)
                elif getattr(device, "type", "") == "cuda":
                    try:
                        table = compile_accelerated(selected.mapping.layers[1], device)
                    except torch.cuda.OutOfMemoryError:
                        table = compile_table(selected.mapping.layers[1])
                else:
                    table = compile_table(selected.mapping.layers[1])
            except MemoryError:
                return selected
            self.cached = (key, table)
            return PreparedLookup(selected, table)
