"""Verify equivalent reference encodings through live playback and final video export."""

from argparse import ArgumentParser
from pathlib import Path
from time import monotonic, sleep

import torch

from probe_gros_local_editor_channel import request, serving
from probe_target_mirror_chroma import digest, json_to
from probe_warmth_development_workbench import CHECKPOINT, research13
from verify_reference_alpha import references, upload
from verify_spatial_cmyk_icc import TAGGED_FIXTURE_SHA, prepared_images


SOURCE_SHA = '8205a0d43b39dccc22dc5d1d91c155b7a2cd255dc525a29cbd277bed3884c818'
CUT = 30
STRENGTH = .8
ROUTES = {'live': '/api/video-strength-preview', 'export': '/api/export'}


def video_job(server, route, payload, path, preview):
    job = request(server, route, payload)
    deadline = monotonic() + 90
    while job['status'] in ('queued', 'running'):
        if monotonic() > deadline:
            raise TimeoutError(route)
        sleep(.05)
        job = request(server, '/api/jobs/' + job['id'])
    if job['status'] != 'done':
        raise RuntimeError(job.get('error', job['status']))
    settings = job['settings']
    metadata = settings['output_metadata']
    expected_size = (960, 270) if preview else (640, 360)
    assert (settings['width'], settings['height']) == expected_size
    assert settings['frames'] == 90 and settings['fps'] == 30 and metadata['has_audio']
    assert settings['video_cut_frames_applied'] == [CUT]
    if preview:
        assert settings['preview_panel_width'] == 480
    path.write_bytes(request(server, job['result_url']))
    return {'sha256': digest(path), 'frames': settings['frames'], 'fps': settings['fps'],
            'size': list(expected_size), 'applied_cuts': settings['video_cut_frames_applied'], 'has_audio': True}


def run(fixtures, archived, video, output, reverse):
    if digest(archived) != TAGGED_FIXTURE_SHA or digest(video) != SOURCE_SHA:
        raise ValueError('Changed video or tagged fixture')
    torch.set_num_threads(2)
    output.mkdir(parents=True)
    photos = prepared_images(archived, fixtures, output)
    groups = {'alpha': references(fixtures, output, 'fuji'),
              'cmyk': {role: photos['archive'][role] for role in ('icc', 'srgb')}}
    results = {}
    with serving(research13(output / 'data')) as server:
        assert server.store.engine.checkpoint_sha == CHECKPOINT
        target = upload(server, video)
        for group, files in groups.items():
            results[group] = {}
            for label, reference in sorted(files.items(), reverse=reverse):
                guide = upload(server, reference)
                mapping = request(server, '/api/analyze', {'target_id': target, 'reference_id': guide})['mapping_id']
                cut_body = {'media_id': target, 'mapping_id': mapping, 'video_cut_frames': [CUT]}
                variants = {'live': cut_body, 'export': dict(cut_body, kind='mp4', strength=STRENGTH)}
                results[group][label] = {
                    kind: video_job(server, ROUTES[kind], body, output / f'{group}-{label}-{kind}.mp4', kind == 'live')
                    for kind, body in sorted(variants.items(), reverse=reverse)
                }
    json_to(output / 'result.json', {'checkpoint_sha256': CHECKPOINT, 'video_source_sha256': SOURCE_SHA,
                                    'export_strength': STRENGTH, 'outputs': results})
    for rows in results.values():
        for kind in ROUTES:
            assert len({result[kind]['sha256'] for result in rows.values()}) == 1


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    for name in ('fixtures', 'archived', 'video', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--reverse', action='store_true')
    run(**vars(parser.parse_args()))
