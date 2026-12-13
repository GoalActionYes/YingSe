"""Find plausible frames cheaply. Only the existing full-size verifier can accept one."""
from __future__ import annotations

import math
import re
import subprocess

import numpy as np
from PIL import Image

from reference_color_app import media
from reference_color_app.aligned_reference import fit_aligned

WIDTH, HEIGHT = 96, 64
WINDOW_SECONDS, FRAME_LIMIT, MAX_CHECKS = 60, 3600, 4
PTS = re.compile(rb"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([-+\d.eE]+)")


def _preview_frames(path, color_filter, start, length):
    filters = [color_filter, f"scale={WIDTH}:{HEIGHT}:flags=area", "format=gray", "showinfo"]
    args = [str(media.ffmpeg_path()), "-hide_banner", "-nostdin", "-nostats", "-v", "info",
            "-ss", f"{start:.6f}", "-t", f"{length:.6f}", "-i", str(path),
            "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", ",".join(filter(None, filters)),
            "-fps_mode", "passthrough", "-frames:v", str(FRAME_LIMIT), "-pix_fmt", "gray",
            "-f", "rawvideo", "pipe:1"]
    proc = subprocess.run(args, capture_output=True, timeout=17,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    samples = np.frombuffer(proc.stdout, dtype=np.uint8)
    if proc.returncode or not len(samples) or len(samples) % (WIDTH * HEIGHT):
        raise ValueError("无法读取定位缩略图")
    frames = samples.reshape(-1, HEIGHT, WIDTH)
    # showinfo can describe one additional buffered frame before -frames:v stops the encoder.
    stamps = np.array([float(x) for x in PTS.findall(proc.stderr)[:len(frames)]]) + start
    if len(stamps) != len(frames) or not np.isfinite(stamps).all() or (np.diff(stamps) < 0).any():
        raise ValueError("定位时间戳不完整")
    return frames, stamps


def _edge_vectors(images):
    x = images.astype(np.float32)
    edges = np.concatenate([np.diff(x, axis=1).reshape(len(x), -1),
                            np.diff(x, axis=2).reshape(len(x), -1)], axis=1)
    edges -= edges.mean(1, keepdims=True)
    norm = np.sqrt(np.sum(edges * edges, axis=1, keepdims=True))
    return edges / np.maximum(norm, 1.0)


def _rank(frames, ref_gray):
    query = _edge_vectors(ref_gray[None])[0]
    chunks = []
    for i in range(0, len(frames), 96):
        vectors = _edge_vectors(frames[i:i+96])
        chunks.append(np.einsum("ij,j->i", vectors, query))
    return np.concatenate(chunks)


def _seek(stamp):
    # showinfo uses six significant digits. Seek just *before* inexact timestamps.
    if abs(stamp - round(stamp, 3)) < 1e-8:
        return max(0., round(stamp, 3))
    return max(0., round(stamp - 0.0001, 6))


def locate(store, target, reference, cursor=0.):
    """Time in seconds from media start. Failure leaves the user's cursor unchanged."""
    result = dict(status="not_applicable", matched=False, seconds=cursor, examined=0, checked=0)
    if target["kind"] != "video" or reference["kind"] != "image":
        return result
    metadata = media.probe_media(target["path"])
    duration = metadata["duration_seconds"]
    if not math.isfinite(cursor) or not 0 <= cursor < duration:
        raise ValueError("选帧时间须在视频范围内")
    if metadata.get("hdr_unsupported"):
        return dict(result, status="unsupported")
    ref, _, _, alpha = store._reference_inputs(reference)
    if alpha is not None:
        return dict(result, status="alpha")
    thumb = Image.fromarray(ref).convert("L").resize((WIDTH, HEIGHT), Image.Resampling.BOX)
    gray = np.asarray(thumb)
    if gray.std() < 2.0:
        return dict(result, status="flat")
    length = min(WINDOW_SECONDS, duration)
    start = min(max(0., cursor - length / 2), duration - length)
    result.update(start_seconds=start, window_seconds=length, limited=duration > length)
    try:
        frames, stamps = _preview_frames(target["path"], store.video_color_filter(metadata), start, length)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return dict(result, status="scan_unavailable")
    scores = _rank(frames, gray)
    result.update(examined=len(frames), limited=result["limited"] or len(frames) == FRAME_LIMIT)
    for index in np.argsort(-scores, kind="stable")[:MAX_CHECKS]:
        if scores[index] < .65:
            break
        seek = _seek(float(stamps[index]))
        if seek >= duration:
            continue
        result["checked"] += 1
        try:
            source, decoded = store.decode(target, seek)
            alignment = fit_aligned(source, ref)
        except (OSError, ValueError, np.linalg.LinAlgError):
            continue
        if alignment["accepted"]:
            return dict(result, matched=True, status="verified", seconds=seek,
                        preview_seconds=float(stamps[index]), pts=decoded["actual_frame_pts_seconds"],
                        edge_score=float(scores[index]), holdout_mae=alignment["holdout_mae"])
    return dict(result, status="not_verified")
