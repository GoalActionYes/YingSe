"""Optional frozen curve route. Uses just the reference, never the desired output."""
from pathlib import Path

import numpy as np

from .frozen import CHECKSUM, apply, load_model, prepare

ROOT = Path(__file__).resolve().parents[3]
BUNDLED = ROOT.name == "app" and ROOT.parent.name == "运行依赖"
WEIGHTS = ((ROOT.parent / "tone.npz",) if BUNDLED else (ROOT / "outputs/2026-12-13-映色最终课程版" / "运行依赖" / "tone.npz",
           ROOT / "outputs/2026-12-13-映色冲刺验证" / "curve-b1" / "tone.npz"))


def model():
    for path in WEIGHTS:
        if path.is_file():
            try:
                return load_model(path)
            except (ValueError, OSError, KeyError) as exc:
                raise ValueError("参考曲线文件校验失败，请恢复本机原文件或改用 13 号分区。") from exc
    raise ValueError("未找到参考曲线权重，请恢复本机 tone.npz 或改用 13 号分区。")


def continuous_grid(key):
    """Compute 64^3 *unrounded* RGB nodes in sRGB, including gamut limits."""
    axis = np.linspace(0., 1., 64, dtype=np.float32)
    x = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), axis=-1)
    if key["method"] == "cast":
        return np.clip(x + np.array(key["shift"], np.float32) / 255, 0., 1.)
    curve = np.array(key["knots"], np.float32)
    y = (.2126*x[..., 0] + .7152*x[..., 1] + .0722*x[..., 2])[..., None]
    u = y * (len(curve) - 1)
    lo = u[..., 0].astype(np.int32).clip(0, len(curve)-2)
    t = u - lo[..., None].astype(np.float32)
    f = curve[lo] * (1-t) + curve[lo+1] * t
    return np.clip(f[..., :3] + (x-y) * f[..., 3:], 0., 1.)
