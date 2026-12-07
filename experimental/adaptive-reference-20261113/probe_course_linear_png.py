"""Replay equivalent linear PNG and sRGB inputs through the course workbench."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
from subprocess import check_output
import sys

import numpy as np
from PIL import Image, PngImagePlugin


CASES = {
    'portrait': ('jianying-native-cross-scene-20261207/target-original.png',
                 'jianying-native-cross-scene-20261207/reference-light-and-warm-look.png'),
    'jersey': ('local-edit-toggle-v1/872-1268/target.png', 'local-edit-toggle-v1/872-1268/local-reference.png'),
}
PROBE_IMAGE_SHA = '0448508b52ae28f5dc321ff29484883c265810d458e21ad04cd1d2283ad6568f'
CHROMATICITY = (31270, 32900, 64000, 33000, 30000, 60000, 15000, 6000)


def digest(data):
    return sha256(data).hexdigest()


def encode(linear_bytes):
    values = linear_bytes / 255.
    encoded = np.where(values <= .0031308, values * 12.92, 1.055 * values**(1 / 2.4) - .055)
    return np.rint(encoded * 255).astype(np.uint8)


def equivalents(reference, destination):
    with Image.open(reference) as source:
        alpha = source.getchannel('A') if 'A' in source.getbands() else None
        values = np.asarray(source.convert('RGB')) / 255.
    linear = np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055)**2.4)
    samples = np.rint(linear * 255).astype(np.uint8)
    tags = PngImagePlugin.PngInfo()
    tags.add(b'gAMA', struct.pack('>I', 100000))
    tags.add(b'cHRM', struct.pack('>8I', *CHROMATICITY))
    destination.mkdir()
    paths = {}
    for name, pixels, color_info in (('linear', samples, tags), ('srgb', encode(samples), None)):
        path = destination / f'{name}.png'
        rendered = Image.fromarray(pixels)
        if alpha is not None:
            rendered.putalpha(alpha)
        rendered.save(path, pnginfo=color_info)
        paths[name] = path
    return paths


def verify_video(out, ffmpeg_path):
    cmd = [str(ffmpeg_path()), '-v', 'error', '-nostdin', '-i', str(out)]
    frames = check_output([*cmd, '-map', '0:v:0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'], timeout=45)
    pcm = check_output([*cmd, '-map', '0:a:0', '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1'], timeout=45)
    if len(frames) != 90 * 360 * 640 * 3 or not pcm:
        raise ValueError('Unexpected video dimensions, frame count or missing audio')
    return {'frame_count': 90, 'rgb': digest(frames), 'pcm': digest(pcm), 'pcm_bytes': len(pcm)}


def run(base, checkout, out, reverse, baseline):
    sys.path[:0] = [str(checkout / 'experimental/adaptive-reference-20261113'), str(checkout)]
    from probe_jianying_course_paired import serving
    from probe_course_png_cicp import export as encode_export
    from reference_color_app.media import ffmpeg_path
    from verify_irregular_alpha import export, mae, read_rgb, upload
    from spatial_workbench import make_spatial_workbench

    out.mkdir()
    figures = {case: equivalents(base / source, out / case) for case, (_, source) in CASES.items()}
    control = base / 'course-png-linear-20261207/g10n2c08.png'
    if digest(control.read_bytes()) != PROBE_IMAGE_SHA:
        raise ValueError('Wrong PNG Suite fixture')
    order = ('srgb', 'linear') if reverse else ('linear', 'srgb')
    info = {}
    delivery = {}
    server = make_spatial_workbench(out / 'app-data', enhanced=True, monochrome_reference=True)
    with serving(server):
        item = upload(server, control)
        decoded, metadata = server.store.decode(server.store.get_media(item))
        expected = encode(read_rgb(control.read_bytes()))
        control_delta = mae(decoded.astype(np.int16), expected.astype(np.int16))
        info['png_suite'] = {'mae': control_delta, 'decoded_rgb_sha256': digest(decoded.tobytes()),
                             'policy': metadata['spatial_color_preparation']['policy']}
        cases = list(CASES)
        for case in reversed(cases) if reverse else cases:
            path = out / case
            target = upload(server, base / CASES[case][0])
            outputs = {}
            for name in order:
                reference = upload(server, figures[case][name])
                photo = path / f'{name}-graded.png'
                preview, _ = export(server, target, reference, photo)
                (path / f'{name}-preview.png').write_bytes(preview)
                identity = path / f'{name}-target.png'
                encode_export(server, reference, reference, identity, identity=True)
                outputs[name] = {'fixture': digest(figures[case][name].read_bytes()),
                                 'photo': digest(photo.read_bytes()), 'preview': digest(preview),
                                 'target_identity': digest(identity.read_bytes())}
            errors = {}
            for label in ('graded', 'preview', 'target'):
                left = read_rgb((path / f'linear-{label}.png').read_bytes())
                right = read_rgb((path / f'srgb-{label}.png').read_bytes())
                errors[label] = mae(left, right)
                if not baseline:
                    np.testing.assert_array_equal(left, right)
            info[case] = {'files': outputs, 'mae': errors}

        if not baseline:
            video = base / 'reference-alpha-video-with-tone.mp4'
            assert digest(video.read_bytes()) == '8205a0d43b39dccc22dc5d1d91c155b7a2cd255dc525a29cbd277bed3884c818'
            movie_target = upload(server, video)
            fixed = base / 'irregular-alpha-course-candidate-20261207-b'
            references = equivalents(fixed / 'cube-reference-clear-black.png', out / 'aligned')
            cube_target = upload(server, fixed / 'cube-source.png')
            for name in order:
                movie = out / f'{name}.mp4'
                export(server, movie_target, upload(server, figures['portrait'][name]), movie)
                cube = out / f'{name}.cube'
                _, details = export(server, cube_target, upload(server, references[name]), cube)
                assert details['certified_aligned']['accepted']
                delivery[name] = verify_video(movie, ffmpeg_path) | {
                    'mp4': digest(movie.read_bytes()), 'sRGB_cube': digest(cube.read_bytes()),
                }
            assert delivery['srgb'] == delivery['linear']
    assert control_delta > 0 if baseline else control_delta == 0
    if baseline:
        assert info['portrait']['mae']['graded'] > 2
    report = {
        'checkout': check_output(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], text=True).strip(),
        'spatial_store_sha256': digest((checkout / 'experimental/adaptive-reference-20261113/spatial_store.py').read_bytes()),
        'input_sha256': PROBE_IMAGE_SHA,
        'image_and_preview': info,
        'delivery': delivery,
    }
    data = json.dumps(report, indent=2, sort_keys=True) + '\n'
    (out / 'evidence.json').write_text(data, encoding='utf-8', newline='\n')
    print(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for item in ('base', 'checkout', 'out'):
        parser.add_argument(item, type=Path)
    parser.add_argument('--reverse', action='store_true')
    parser.add_argument('--baseline', action='store_true')
    run(**vars(parser.parse_args()))
