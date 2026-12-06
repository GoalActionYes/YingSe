"""Own an isolated server and a fresh headless browser; never attach to user sessions."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading

import numpy as np
from PIL import Image

from independent_coco import ROOT, digest
from spatial_workbench import make_spatial_workbench
from reference_color_app.media import ffmpeg_path, probe_media


def run_owned_browser(command, timeout=240):
    """Contain Node and its descendants. Node waits for stdin before launching Edge."""
    if os.name != 'nt':
        raise RuntimeError('This verifier currently requires Windows process-tree containment')
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [('process_time', ctypes.c_int64), ('job_time', ctypes.c_int64),
                    ('flags', wintypes.DWORD), ('min_working_set', ctypes.c_size_t),
                    ('max_working_set', ctypes.c_size_t), ('active_processes', wintypes.DWORD),
                    ('affinity', ctypes.c_size_t), ('priority', wintypes.DWORD),
                    ('scheduling', wintypes.DWORD)]

    class IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in
                    ('read_ops', 'write_ops', 'other_ops', 'read_bytes', 'write_bytes', 'other_bytes')]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [('basic', BasicLimits), ('io', IoCounters),
                    ('process_memory', ctypes.c_size_t), ('job_memory', ctypes.c_size_t),
                    ('peak_process_memory', ctypes.c_size_t), ('peak_job_memory', ctypes.c_size_t)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    process = None
    try:
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
        # The test runner cannot launch a browser until containment succeeds.
        if not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            stdout, stderr = process.communicate('go\n', timeout=timeout)
        except subprocess.TimeoutExpired as error:
            kernel.CloseHandle(job)
            job = None
            stdout, stderr = process.communicate(timeout=10)
            raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr) from error
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    finally:
        if job:
            kernel.CloseHandle(job)
        if process is not None and process.poll() is None:
            process.kill()
            process.communicate(timeout=10)


def verify_editing_mov(server, fixtures, out, receipt):
    from editing_movie import parse_timing, timing_command
    from spatial_jobs import grade_video_frame

    ffmpeg = str(ffmpeg_path())
    source, result = fixtures / 'input-audio.mp4', out / 'browser-editing.mov'
    read = lambda args: subprocess.check_output(
        [ffmpeg, '-nostdin', '-v', 'error', '-xerror', '-filter_threads', '1', *map(str,args)],
        timeout=45, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    source_timing, result_timing = (parse_timing(subprocess.check_output(
        timing_command(ffmpeg, path), text=True, timeout=20)) for path in (source, result))
    assert source_timing == result_timing and result_timing.frames == 75
    data = receipt['settings']
    record = server.store.get_mapping_record(data['mapping_id'])
    assert not record['diagnostics']['certified_aligned']['accepted']
    ref, ref_original, _ = server.store.decode_reference(server.store.get_media(record['reference_id']))
    state = server.manager.temporal_state()
    decoded = read(['-i', source, '-map', '0:v:0', '-fps_mode', 'passthrough',
                    '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'])
    frames = np.frombuffer(decoded, dtype=np.uint8).reshape(75,360,640,3)
    expected = []
    for index, frame in enumerate(frames):
        if index == 30:
            state.reset()
        expected.append(grade_video_frame(server.store.engine, frame, ref, data['strength'],
                                          data['adjustments'], state, original_reference=ref_original))
    expected = np.stack(expected)
    transfer = ('zscale=matrixin=709:primariesin=709:transferin=709:rangein=limited:'
                'matrix=gbr:primaries=709:transfer=iec61966-2-1:range=full,format=gbrp,format=rgb24')
    round_trip = read(['-i', result, '-map', '0:v:0', '-vf', transfer, '-fps_mode', 'passthrough',
                       '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'])
    output = np.frombuffer(round_trip, dtype=np.uint8).reshape(expected.shape)
    residual = output.astype(np.int16)-expected
    errors = np.abs(residual)
    dark = expected.max(axis=-1)<=64
    per_frame_dark = [float(error[mask].mean()) for error,mask in zip(errors,dark,strict=True) if mask.any()]
    stable = (np.abs(frames[1:].astype(np.int16) - frames[:-1]) <= 2).all(axis=-1)
    transitions = np.abs(residual[1:] - residual[:-1])
    adjacent = [float(error[mask].mean()) for error,mask in zip(transitions,stable,strict=True) if mask.sum() >= 1000]
    peak_whole = float(errors.mean(axis=(1,2,3)).max())
    peak_dark, peak_adjacent = max(per_frame_dark), max(adjacent)
    assert peak_whole <= 3 and peak_dark <= 3 and peak_adjacent <= 1.5
    audio = [np.frombuffer(read(['-i', path, '-map', '0:a:0', '-acodec', 'pcm_s16le',
                         '-f', 's16le', 'pipe:1']), dtype='<i2').astype(np.int32) for path in (source,result)]
    assert audio[0].shape == audio[1].shape
    peak_audio = int(np.abs(audio[0]-audio[1]).max())
    assert peak_audio <= 1
    return dict(frames=result_timing.frames, fps=str(result_timing.rate), sha256=digest(result),
                peak_frame_mean_rgb8=peak_whole, peak_dark_mean_rgb8=peak_dark,
                comparable_transitions=len(adjacent), peak_adjacent_residual_rgb8=peak_adjacent,
                native_audio_samples=len(audio[0]), peak_audio_pcm16_error=peak_audio)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--fixtures', required=True, type=Path)
    parser.add_argument('--browser-executable', required=True, type=Path)
    parser.add_argument('--playwright-module', required=True, type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--require-aligned', action='store_true')
    mode.add_argument('--require-fixed-cube', action='store_true')
    mode.add_argument('--require-video-playback', action='store_true')
    mode.add_argument('--require-video-cuts', action='store_true')
    mode.add_argument('--require-live-strength', action='store_true')
    parser.add_argument('--require-editing-mov', action='store_true')
    parser.add_argument('--reference-padding', type=Path, help='Padded copy of the chosen reference fixture')
    parser.add_argument('--monochrome-reference', action='store_true',
                        help='Run the same browser workflow with the black-and-white candidate enabled')
    args = parser.parse_args()
    if not args.run or Path(args.run).name != args.run or args.run in ('.', '..'):
        raise ValueError('Run must be a single directory name')
    fixtures = args.fixtures.resolve()
    for name in ('target.png', 'reference.png', 'input-audio.mp4'):
        if not (fixtures / name).is_file():
            raise FileNotFoundError(fixtures / name)
    for path in (args.browser_executable, args.playwright_module):
        if not path.is_file():
            raise FileNotFoundError(path)
    node = shutil.which('node')
    if not node:
        raise RuntimeError('Existing Node executable required; this verifier installs nothing')
    out = ROOT / 'outputs/adaptive-reference-20261113/spatial-workbench' / args.run
    out.mkdir(parents=True, exist_ok=False)
    server = make_spatial_workbench(out / 'data', enhanced=True, monochrome_reference=args.monochrome_reference)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    report = dict(checkpoint_sha256=server.store.engine.checkpoint_sha,
                  fixtures={name: digest(fixtures / name) for name in
                            ('target.png', 'reference.png', 'input-audio.mp4')})
    try:
        command = [
            node, str(Path(__file__).with_suffix('.cjs')),
            f'http://127.0.0.1:{server.server_port}', str(fixtures), str(out),
            str(args.browser_executable.resolve()), str(args.playwright_module.resolve()),
            'aligned-cube-mov' if args.require_editing_mov else 'aligned-cube' if args.require_fixed_cube else 'aligned' if args.require_aligned else 'live' if args.require_live_strength else 'cuts' if args.require_video_cuts else
            'playback' if args.require_video_playback else 'ordinary',
        ]
        if args.reference_padding is not None:
            command.append(str(args.reference_padding.resolve(strict=True)))
        try:
            result = run_owned_browser(command)
        except subprocess.TimeoutExpired as error:
            (out / 'browser.stdout.log').write_text(error.output or '', encoding='utf-8')
            (out / 'browser.stderr.log').write_text(error.stderr or '', encoding='utf-8')
            report['failure'] = 'Browser timeout; owned process job closed'
            raise
        (out / 'browser.stdout.log').write_text(result.stdout, encoding='utf-8')
        (out / 'browser.stderr.log').write_text(result.stderr, encoding='utf-8')
        if result.returncode:
            raise RuntimeError(f'Browser verification failed; inspect {out}/browser.stderr.log')
        report['browser'] = json.loads((out / 'browser-results.json').read_text(encoding='utf-8'))
        png_settings = report['browser']['png_export']['settings']
        if args.require_aligned or args.require_fixed_cube or args.require_editing_mov:
            for kind in ('png_export','mp4_export'):
                mapping=server.store.get_mapping_record(report['browser'][kind]['settings']['mapping_id'])
                assert mapping['diagnostics']['certified_aligned']['accepted'], kind
            report['certified_aligned_photo_and_video']=True
        if args.require_fixed_cube or args.require_editing_mov:
            report['cube_readback'] = {}
            cube_exports = (('cube_photo', 'photo', False), ('cube_from_video_frame', 'video', False),
                            ('cube_photo_gamma24', 'photo-gamma24', True), ('cube_video_gamma24', 'video-gamma24', True))
            for key, name, gamma24 in cube_exports:
                params = report['browser'][key]['settings']
                record = server.store.get_mapping_record(params['mapping_id'])
                media = server.store.get_media(params['media_id'])
                original, _ = server.store.decode(media, record['analysis_time'])
                direct = server.store.render(params['mapping_id'], original, params['strength'], params['adjustments'])
                Image.fromarray(original).save(out / f'cube-input-{name}.png')
                filename = f'browser-{name}.cube'
                height, width = original.shape[:2]
                normalized = original / np.float32(255)
                if gamma24:
                    linear = np.where(normalized <= .04045, normalized / 12.92, ((normalized + .055) / 1.055)**2.4)
                    normalized = linear**(1/2.4)
                planar = np.ascontiguousarray(normalized.transpose(2, 0, 1)[[1, 2, 0]], dtype='<f4')
                for interpolation in ('trilinear', 'tetrahedral'):
                    filtergraph = f'lut3d=file={filename}:interp={interpolation}'
                    launcher = [str(ffmpeg_path()), '-v', 'error', '-filter_threads', '1']
                    readback = [('gbrpf32le', ['-f', 'rawvideo', '-pixel_format', 'gbrpf32le',
                                              '-video_size', f'{width}x{height}', '-i', 'pipe:0'], planar.tobytes())]
                    if not gamma24:
                        readback.insert(0, ('rgb24', ['-i', f'cube-input-{name}.png'], None))
                    for pixel_format, source_args, payload in readback:
                        decoded = subprocess.check_output(
                            [*launcher, *source_args, '-vf', filtergraph,
                             '-f', 'rawvideo', '-pix_fmt', pixel_format, 'pipe:1'],
                            cwd=out, input=payload, timeout=30,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                        if pixel_format == 'gbrpf32le':
                            rgb = np.frombuffer(decoded, dtype='<f4').reshape(3, height, width)[[2, 0, 1]]
                            values = np.clip(rgb.transpose(1, 2, 0), 0, 1)
                            if gamma24:
                                linear = values**2.4
                                values = np.where(linear <= .0031308, linear * 12.92, 1.055 * linear**(1/2.4) - .055)
                            applied = np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8)
                        else:
                            applied = np.frombuffer(decoded, dtype=np.uint8).reshape(original.shape)
                        error = np.abs(applied.astype(np.int16) - direct)
                        mae, p99, maximum = float(error.mean()), float(np.quantile(error, .99)), int(error.max())
                        scores = dict(mae=mae, p99=p99, max=maximum, passes_gate=mae <= .5 and p99 <= 2 and maximum <= 4)
                        report['cube_readback'][f'{name}_{interpolation}_{pixel_format}'] = scores
                        # Keep the original 8-bit gate result separately from the float path.
                        if pixel_format == 'gbrpf32le':
                            assert scores['passes_gate'], scores
                report['cube_readback'][name + '_cube_sha256'] = digest(out / filename)
        source, _ = server.store.decode(server.store.get_media(png_settings['media_id']))
        expected = server.store.render(png_settings['mapping_id'], source,
                                       png_settings['strength'], png_settings['adjustments'])
        with Image.open(out / 'browser-export.png') as image:
            actual = np.array(image.convert('RGB'))
        assert actual.shape == (1080, 1920, 3) and np.array_equal(actual, expected)
        report['browser_png_verified'] = dict(dimensions=[1920, 1080], exact_renderer_match=True,
                                             sha256=digest(out / 'browser-export.png'))
        video_path = out / 'browser-export.mp4'
        metadata = probe_media(video_path)
        assert metadata['width'] == 640 and metadata['height'] == 360
        assert metadata['has_audio'] and abs(metadata['duration_seconds'] - 3) < .1
        decoded_video = subprocess.run([str(ffmpeg_path()), '-v', 'error', '-i', str(video_path),
                                        '-an', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'],
                                       capture_output=True, timeout=30,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        assert decoded_video.returncode == 0 and len(decoded_video.stdout) == 90 * 640 * 360 * 3
        report['browser_mp4_verified'] = dict(dimensions=[640, 360], frames=90, has_audio=True,
                                             duration_seconds=metadata['duration_seconds'],
                                             sha256=digest(video_path))
        if args.require_editing_mov:
            report['editing_mov_verified'] = verify_editing_mov(server, fixtures, out, report['browser']['editing_mov'])
        if args.require_live_strength:
            packed = probe_media(out / 'browser-live-source.mp4')
            assert packed['has_audio'] and (packed['width'], packed['height']) == (960, 270)
            report['live_preview_media'] = dict(width=packed['width'], height=packed['height'],
                                                has_audio=True, duration_seconds=packed['duration_seconds'])
        if args.require_video_playback or args.require_video_cuts or args.require_live_strength:
            clean_path = out / 'browser-video-auto.mp4'
            auto_video = subprocess.check_output(
                [str(ffmpeg_path()), '-v', 'error', '-i', str(clean_path), '-an', '-f', 'rawvideo',
                 '-pix_fmt', 'rgb24', 'pipe:1'], timeout=30,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            assert len(auto_video)==len(decoded_video.stdout)
            baseline=np.frombuffer(auto_video,np.uint8).reshape(90,360,640,3)
            manual=np.frombuffer(decoded_video.stdout,np.uint8).reshape(baseline.shape)
            luma = np.array([.2126,.7152,.0722], np.float32)
            differences = manual.astype(np.float32) - baseline
            y = differences @ luma
            per_frame = np.abs(differences).mean(axis=(1,2,3))
            assert per_frame.min() > 2 and y.mean() > 2
            assert probe_media(clean_path)['has_audio']
            report['video_manual_comparison']=dict(
                reference_strength=.8, brightness=18, temperature=12,
                adjusted_minus_auto_abs_rgb8_mean=float(per_frame.mean()),
                adjusted_minus_auto_abs_rgb8_min_frame=float(per_frame.min()),
                adjusted_minus_auto_mean_luma_rgb8=float(y.mean()),
                baseline_sha256=digest(clean_path), adjusted_sha256=digest(video_path))
        report['passed'] = report['browser']['passed']
        report['scope'] = 'Fresh headless browser with isolated app data; not visible desktop or subjective color acceptance'
        report['verifier_sha256'] = {p.name: digest(p) for p in
                                    (Path(__file__), Path(__file__).with_suffix('.cjs'))}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        (out / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
