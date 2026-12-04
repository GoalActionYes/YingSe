"""Compare an existing 30-second playback preview with ordinary video exports."""

import argparse
from contextlib import ExitStack, contextmanager
from itertools import groupby
import json
from pathlib import Path
import subprocess
import threading
import time

import numpy as np
from PIL import Image
import torch

from probe_spatial_video_history import ffmpeg
from probe_spatial_video_stage_timing import CHECKPOINT, REFERENCE, checked, digest, request
from reference_color_app.media import ffmpeg_path
from spatial_workbench import make_spatial_workbench


SOURCE = ('adaptive-reference-20261113/douka-native-cuts-a/douka-window-input.mp4',
          'b77389bdd2306ba8af712d8bfed1e22577077725e851b6e33cd60263a737a86e')
FULL = ('adaptive-reference-20261113/douka-native-cuts-explicit-reset/existing/result.mp4',
        'cdf70c489737b5d8f6dbf0fdd1eb28d2d19ecf3f8ee680878ade51dbd12cf3e8')
WIDTH, HEIGHT, FRAMES = 480, 270, 900
CUT, STRENGTH, LIMIT = 264, .8, 3
KEY_FRAMES = (0, 46, 80, 264, 622, 700, 730, 899)


@contextmanager
def serving(root):
    server = make_spatial_workbench(root, enhanced=True)
    with server:
        if server.store.engine.checkpoint_sha != CHECKPOINT:
            raise ValueError('Changed 13 checkpoint')
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}'
        finally:
            server.shutdown()
            worker.join()


def analyze(url, source, guide):
    target = request(url, '/api/media', source, 'target.mp4')['id']
    start = time.perf_counter()
    mapping = request(url, '/api/analyze', {'target_id': target, 'reference_id': guide})
    return {'mapping_id': mapping['mapping_id'], 'media_id': target, 'video_cut_frames': [CUT]}, time.perf_counter() - start


def submit(url, route, body, destination, width):
    start = time.perf_counter()
    job_id = request(url, route, body)['id']
    while time.perf_counter() - start < 180:
        job = request(url, f'/api/jobs/{job_id}')
        if job['status'] == 'done':
            break
        if job['status'] not in ('queued', 'running'):
            raise RuntimeError(job.get('error', job['status']))
        time.sleep(.15)
    else:
        raise TimeoutError(route)
    wall = time.perf_counter() - start
    settings = job['settings']
    metadata = settings['output_metadata']
    actual = (settings['width'], settings['height'], settings['fps'], settings['frames'],
              settings['video_cut_frames_applied'], metadata['has_audio'])
    if actual != (width, HEIGHT, 30, FRAMES, [CUT], False):
        raise AssertionError(f'Unexpected output {actual} for {route}')
    if width == WIDTH * 2 and settings.get('preview_panel_width') != WIDTH:
        raise AssertionError('Unexpected preview panel width')
    raw = request(url, job['result_url'])
    destination.write_bytes(raw)
    return {'sha256': digest(raw), 'seconds': wall, 'settings': settings}


@contextmanager
def decode(path, width, scale=False):
    resize = ['-vf', f'scale={width}:{HEIGHT}'] if scale else []
    command = [str(ffmpeg_path()), '-nostdin', '-v', 'error', '-i', str(path), '-map', '0:v:0',
               *resize, '-pix_fmt', 'rgb24', '-c:v', 'rawvideo', '-threads', '1', '-f', 'rawvideo', 'pipe:1']
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    try:
        yield process.stdout
        if process.stdout.read(1) or process.wait(timeout=15):
            raise ValueError(f'Extra or failed decode: {path}')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()


def frame(stream, width):
    raw = stream.read(width * HEIGHT * 3)
    return np.frombuffer(raw, np.uint8).reshape(HEIGHT, width, 3)


def summarize(errors):
    intervals = []
    for above, indices in groupby(range(len(errors)), key=lambda index: errors[index] > LIMIT):
        if above:
            run = list(indices)
            intervals.append([run[0], run[-1]])
    return {'mean': float(np.mean(errors)), 'p95': float(np.percentile(errors, 95)), 'max': max(errors),
            'max_frame': int(np.argmax(errors)), 'above_count': sum(value > LIMIT for value in errors),
            'above_intervals': intervals, 'key_frames': {index: errors[index] for index in KEY_FRAMES}}


def compare(packed, same, full, output):
    errors = {'preview_vs_480': [], 'preview_vs_640_resized': [], 'export_480_vs_640_resized': []}
    with ExitStack() as stack:
        preview = stack.enter_context(decode(packed, WIDTH * 2))
        control = stack.enter_context(decode(same, WIDTH))
        native = stack.enter_context(decode(full, WIDTH, scale=True))
        for index in range(FRAMES):
            left, right = np.split(frame(preview, WIDTH * 2), 2, axis=1)
            mixed = np.rint(left * (1 - STRENGTH) + right * STRENGTH).astype(np.uint8)
            same_frame, full_frame = frame(control, WIDTH), frame(native, WIDTH)
            for key, pair in zip(errors, ((mixed, same_frame), (mixed, full_frame), (same_frame, full_frame))):
                errors[key].append(float(np.abs(pair[0].astype(np.int16) - pair[1]).mean()))
            if index in KEY_FRAMES:
                Image.fromarray(np.concatenate((mixed, same_frame, full_frame), axis=1)).save(output / f'frame-{index:03}.png')
    return {key: summarize(values) for key, values in errors.items()}


def run(fixtures, output, export_first):
    torch.set_num_threads(4)
    source = checked(fixtures, *SOURCE)
    reference = checked(fixtures, *REFERENCE)
    checked(fixtures, *FULL)
    output.mkdir(parents=True)
    control = output / 'source-480-lossless.mp4'
    ffmpeg('-i', fixtures / SOURCE[0], '-an', '-vf', f'fps=30,scale={WIDTH}:{HEIGHT}', '-pix_fmt',
           'rgb24', '-c:v', 'libx264rgb', '-crf', '0', '-preset', 'fast', control)
    preview_file, export_file = output / 'packed.mp4', output / 'export-480.mp4'
    with serving(output / 'store') as url:
        guide = request(url, '/api/media', reference, 'reference.png')['id']
        original, original_analysis = analyze(url, source, guide)
        resized, resized_analysis = analyze(url, control.read_bytes(), guide)
        jobs = [('preview', '/api/video-strength-preview', original, preview_file, WIDTH * 2),
                ('export_480', '/api/export', dict(resized, kind='mp4', strength=STRENGTH), export_file, WIDTH)]
        if export_first:
            jobs.reverse()
        results = {key: submit(url, route, body, destination, width) for key, route, body, destination, width in jobs}
    results.update(checkpoint_sha256=CHECKPOINT, source_sha256=SOURCE[1], reference_sha256=REFERENCE[1],
                   export_640_sha256=FULL[1], control_source_sha256=digest(control.read_bytes()),
                   analysis_seconds={'source': original_analysis, 'control': resized_analysis}, strength=STRENGTH,
                   frame_mean_limit=LIMIT, comparisons=compare(preview_file, export_file, fixtures / FULL[0], output))
    (output / 'summary.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixtures', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--export-first', action='store_true')
    args = parser.parse_args()
    run(args.fixtures, args.output, args.export_first)
