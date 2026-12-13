"""Use the exporter's existing MOV timebase and shape checks before the render."""
import subprocess

from editing_movie import parse_timing, timing_command
from reference_color_app import media


def check_mov(source):
    if source["kind"] != "video":
        raise ValueError("MOV 需要视频原片。")
    meta = source["metadata"]
    if meta["width"] % 2 or meta["height"] % 2:
        return dict(supported=False, message="剪辑用 MOV 要求偶数宽高，当前片段可选 MP4。")
    try:
        p = subprocess.run(timing_command(media.ffmpeg_path(), source["path"]), timeout=30,
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if p.returncode:
            raise OSError("frame index")
        timing = parse_timing(p.stdout.decode("ascii"))
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError):
        return dict(supported=None, message="未能预读全部帧率信息。导出时会再核验。")
    except ValueError as exc:
        return dict(supported=False, message=str(exc))
    rate = str(timing.rate)
    return dict(supported=True, fps=rate, frames=timing.frames,
                message=f"原片时间戳检查通过，保留 {rate} fps，共 {timing.frames} 帧。")
