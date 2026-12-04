"""Verify the signed replay from archived directions and the actual output files."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from probe_two_direction_replay import (
    BASELINES, CHANNELS, FILM_REGIONS, PARENT, PARENT_EXPORTS, REGIONS,
    checked_json, checked_rgb, digest, evaluate, frozen_json, input_cases,
    lamps, load_frames, read_manifest, spatial_scope,
)


def arbitrary_gain_bound(slopes, wanted):
    """Exact RGB L1 bound using the plane normal or a weighted line median."""
    first, second = slopes[..., 0], slopes[..., 1]
    normal = np.cross(first, second)
    norm = np.abs(normal).max(axis=-1)
    plane = norm != 0
    bound = np.empty(wanted.shape[:-1], dtype=np.float64)
    bound[plane] = np.abs((normal[plane] * wanted[plane]).sum(axis=-1)) / (3 * norm[plane])

    line = np.where(np.any(first[~plane] != 0, axis=1, keepdims=True), first[~plane], second[~plane])
    desired = wanted[~plane]
    weights = np.abs(line)
    ratios = np.divide(desired, line, out=np.zeros_like(desired, dtype=np.float64), where=line != 0)
    order = np.argsort(ratios, axis=1)
    sorted_weights = np.take_along_axis(weights, order, axis=1)
    median_index = (np.cumsum(sorted_weights, axis=1) * 2 >= weights.sum(axis=1, keepdims=True)).argmax(axis=1)
    gains = ratios[np.arange(len(line)), order[np.arange(len(line)), median_index]]
    bound[~plane] = np.abs(gains[:, None] * line - desired).mean(axis=1)
    return bound


def run(base, first, second):
    a = {file.relative_to(first): digest(file) for file in first.rglob('*') if file.is_file()}
    b = {file.relative_to(second): digest(file) for file in second.rglob('*') if file.is_file()}
    if a != b:
        raise ValueError('Forward and reverse outputs differ')
    result = json.loads((first / 'results.json').read_bytes())
    receipts = checked_json(first / 'exports.json', result['receipt'])
    archives = {key: (base / folder, checked_json(base / folder / 'results.json', identity))
                for key, (folder, identity) in CHANNELS.items()}
    manifest = read_manifest()
    parent = base / PARENT
    archived = checked_json(parent / 'exports.json', PARENT_EXPORTS)
    here = Path(__file__).parent
    skin = frozen_json(here / 'gros-local-editor-cross-regions.json', REGIONS)
    film = checked_json(here / 'gros-portrait-light-regions.json', FILM_REGIONS)
    off_checks, region_checks = 0, 0
    max_bound_difference = 0.
    max_rounding_difference = 0.
    for tag, case in input_cases(base, archives, manifest).items():
        original = checked_rgb(case.target.path, case.target.sha256)
        folder = first / 'mixture' / 'cases' / tag
        files = receipts['mixture']['outputs'][tag]
        images = {role: checked_rgb(folder / f'{role}.png', ref['output']) for role, ref in files.items()}
        if tag.startswith('neg/'):
            for image in images.values():
                np.testing.assert_array_equal(image, original)
                off_checks += 1
            continue
        _, expected = evaluate(tag, base, original, {}, manifest, archives)
        areas, support = spatial_scope(tag, original, manifest, skin, film)
        old = load_frames(parent, archived, tag, case, original)
        wanted = expected.astype(np.int32) - original
        per_lamp = []
        actual = []
        for off, on in lamps(tag):
            np.testing.assert_array_equal(images[off], original)
            np.testing.assert_array_equal(images[on][~support], original[~support])
            off_checks += 1
            directions = np.stack([old[key][on].astype(np.int32) - old[key][off] for key in BASELINES], axis=-1)
            per_lamp.append(arbitrary_gain_bound(directions, wanted))
            actual.append(np.abs(images[on].astype(np.int32) - expected).mean(axis=-1))
        actual = np.mean(actual, axis=0)
        for zone, mask in areas.items():
            bounds = result['fits'][tag]['bounds'][zone]
            for expected_bound, bound in zip(bounds['per_lamp_min_mae'], per_lamp, strict=True):
                gap = abs(float(bound[mask].mean()) - expected_bound)
                assert gap < 1e-8, (tag, zone, gap)
                max_bound_difference = max(max_bound_difference, gap)
                region_checks += 1
            rounding_gap = abs(float(actual[mask].mean()) - bounds['shared_min_mae'])
            assert rounding_gap <= .5 + 1e-8, (tag, zone, rounding_gap)
            max_rounding_difference = max(max_rounding_difference, rounding_gap)
    print(json.dumps({'matching_files': len(a), 'independent_per_lamp_regions': region_checks,
                      'off_and_negative_checks': off_checks, 'max_bound_difference': max_bound_difference,
                      'max_rounding_difference': max_rounding_difference}, sort_keys=True))


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    for item in ('base', 'first', 'second'):
        parser.add_argument(item, type=Path)
    run(**vars(parser.parse_args()))
