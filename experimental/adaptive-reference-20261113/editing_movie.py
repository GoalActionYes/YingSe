"""Exact native video timing and the SDR editing codec configuration."""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil


@dataclass(frozen=True)
class EditingTiming:
    rate: Fraction
    frames: int


def timing_command(ffmpeg, source):
    return [str(ffmpeg), '-v', 'error', '-nostdin', '-xerror', '-copyts', '-i', str(source),
            '-map', '0:v:0', '-c:v', 'copy', '-f', 'framecrc', 'pipe:1']


def parse_timing(framecrc):
    time_base = None
    packets = []
    for line in framecrc.splitlines():
        if line.startswith('#tb 0:'):
            time_base = Fraction(line.split(':', 1)[1].strip())
        elif line.startswith('#sar 0:'):
            sar = line.split(':', 1)[1].strip()
            if sar not in ('0/1', '1/1'):
                raise ValueError('剪辑用 MOV 目前要求方形像素，请使用 MP4 导出。')
        elif line and not line.startswith('#'):
            try:
                fields = line.split(',')
                packets.append((int(fields[2]), int(fields[3])))
            except (ValueError, IndexError) as exc:
                raise ValueError('无法读取源视频时间戳，请使用 MP4 导出。') from exc
    if not time_base or len(packets) < 2:
        raise ValueError('无法确认源视频帧率，请使用 MP4 导出。')
    packets.sort()
    if packets[0][0] != 0:
        raise ValueError('剪辑用 MOV 要求视频时间戳从零起始，请使用 MP4 导出。')
    step = packets[1][0]
    if step <= 0 or any(pts != index * step or duration != step for index, (pts, duration) in enumerate(packets)):
        raise ValueError('剪辑用 MOV 目前要求准确的恒定帧率，请使用 MP4 导出。')
    return EditingTiming(1 / (time_base * step), len(packets))


def to_native_cuts(cuts, rate):
    return sorted({ceil(Fraction(frame, 30) * rate) for frame in cuts})


def encoding_options():
    filters = ('format=gbrpf32le,zscale=matrixin=gbr:primariesin=709:transferin=iec61966-2-1:rangein=full:'
               'matrix=709:primaries=709:transfer=709:range=limited,format=yuv422p10le,setsar=1')
    return ['-vf', filters, '-c:v', 'prores_ks', '-profile:v', '3', '-c:a', 'pcm_s24le']
