"""Verify frozen brightness references and pair with a qualified white-wall target."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from independent_coco import ROOT
from probe_white_wall_reserve import compare, fingerprint, qualify_region
from reference_color_app.media import decode_image


AUDIT_SHA = '98623f80c4ba8501f560897740866ffef4291cd4f755ba00eb19bf2f11834571'
WALL_SHA = '24f11da40b005110ed880281ba021774b7aec1f724337d559240652f3df8b976'
QUALIFICATION_SHA = '222bf07deda28d7ecab468995602706425946c4e94352a69fd8e24d625636dc7'
FILES = ('before', 'edited')
LUMA = np.array([.2126, .7152, .0722])


def checked_json(path, sha, *, tracked=False):
    raw = path.read_bytes()
    recorded = raw.replace(b'\r\n', b'\n') if tracked else raw
    if sha256(recorded).hexdigest() != sha:
        raise ValueError(f'Frozen input changed: {path.name}')
    return json.loads(raw)


def shrink(path):
    decoded = Image.fromarray(decode_image(path))
    decoded.thumbnail((768, 768), Image.Resampling.LANCZOS)
    return np.array(decoded).astype(np.float64)


def measure(before, edited):
    if before.shape != edited.shape:
        raise ValueError('Published versions differ in decoded dimensions')
    height, width = before.shape[:2]
    edge_y, edge_x = round(height * .05), round(width * .05)
    a, b = (pixels[edge_y:height-edge_y, edge_x:width-edge_x] for pixels in (before, edited))
    ach, bch = a @ LUMA, b @ LUMA
    gradients = [np.concatenate(tuple(np.diff(luma, axis=axis).ravel() for axis in (0, 1)))
                 for luma in (ach, bch)]
    norm = np.linalg.norm(gradients[0]) * np.linalg.norm(gradients[1])
    if norm == 0:
        raise ValueError('Published reference has no measurable gradients')
    similarity = float(np.dot(*gradients) / norm)
    support = ((a >= 8) & (a <= 247) & (b >= 8) & (b <= 247)).all(axis=-1)
    if not support.any():
        raise ValueError('Published reference has no common brightness support')
    delta = (bch - ach)[support]
    chroma = (b - a)[support][:, (0, 2)] - delta[:, None]
    coverage = float(support.mean())
    median = float(np.median(delta))
    return dict(analysis_dimensions=[width, height], common_support=coverage, common_pixels=int(support.sum()),
                gradient_cosine=similarity, median_luma_delta=median, mean_luma_delta=float(delta.mean()),
                median_chroma_delta=np.median(chroma, axis=0).tolist(),
                brighter_fraction=float((delta > 0).mean()),
                passes=similarity >= .90 and coverage >= .50 and median >= 1)


def run(pool, walls, output, reverse):
    audit = checked_json(pool / 'audit-a.json', AUDIT_SHA)
    if (pool / 'audit-a.json').read_bytes() != (pool / 'audit-b.json').read_bytes():
        raise ValueError('Paired intake audits differ')
    manifest = checked_json(Path(__file__).with_name('white-wall-reserve-manifest.json'), WALL_SHA, tracked=True)
    qualifications = checked_json(ROOT / 'docs/research/2026-11-20-white-wall-reserve-evidence.json',
                                  QUALIFICATION_SHA, tracked=True)
    selection = checked_json(pool / 'selection.json', audit['selection_sha256'])
    if 'vauxhall' not in audit['source_families_sealed']:
        raise ValueError('Reference family failed intake')
    selection_entry = selection['families']['vauxhall']
    refs = {role: audit['files'][f'vauxhall-{role}'] for role in FILES}
    paths = {role: pool / 'originals' / f'vauxhall-{role}.jpg' for role in FILES}
    stamps = {}
    for role in sorted(FILES, reverse=reverse):
        path = paths[role]
        stamp = fingerprint(path)
        if stamp['bytes_sha256'] != refs[role]['verified_sha256'] or path.stat().st_size != refs[role]['bytes']:
            raise ValueError(f'Changed reference: {role}')
        stamps[role] = stamp
    axis = measure(*(shrink(paths[role]) for role in FILES))
    candidates = {}
    for name in sorted(manifest, reverse=reverse):
        row = manifest[name]
        recorded = qualifications['images'][name]
        if not recorded['qualified']:
            continue
        path = walls / name
        original = fingerprint(path)
        if original['bytes_sha256'] != row['sha256'] or original['pixels_sha256'] != recorded['pixels_sha256']:
            raise ValueError(f'Changed wall picture: {name}')
        region = qualify_region(path, row['box'])
        if region['usable_pixels'] != recorded['usable_pixels'] or not region['qualified']:
            raise ValueError(f'Changed wall region: {name}')
        cross = {role: compare(original, stamp) for role, stamp in stamps.items()}
        eligible = (axis['passes'] and row['author'].strip().casefold() != selection_entry['author'].strip().casefold()
                    and not any(flagged for _, flagged in cross.values()))
        candidates[name] = dict(source=row['source'], sha256=row['sha256'], author=row['author'],
                                distance={role: distance for role, (distance, _) in cross.items()},
                                warning={role: flagged for role, (_, flagged) in cross.items()},
                                eligible=eligible, **region)
    order = sorted((name for name, row in candidates.items() if row['eligible']),
                   key=lambda name: (-candidates[name]['usable_pixels'], name))
    report = dict(audit_sha256=AUDIT_SHA, reference_author=selection_entry['author'],
                  references=refs, axis=axis, targets=candidates,
                  primary=order[0] if order else None, backup=order[1:], formal_evaluation_pairs=0)
    with output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')
    print(json.dumps(dict(axis=axis, selected=report['primary']), sort_keys=True), flush=True)


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    for name in ('pool', 'walls', 'output'):
        cli.add_argument(name, type=Path)
    cli.add_argument('--reverse', action='store_true')
    run(**vars(cli.parse_args()))
