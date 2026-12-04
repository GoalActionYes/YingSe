"""Supplying the regions offline, test whether a nearby neutral removes light bias."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_gros_local_editor_channel import frozen_json
from probe_gros_local_editor_cross import REGIONS, areas_and_weight
from probe_physical_blue_global_fit import display, linear
from probe_warmth_development_workbench import (
    CHANNELS, STRENGTH, checked_json, checked_rgb, evaluate,
    input_cases, json_to, panel, read_manifest, suite_checks,
)
from probe_target_mirror_chroma import save
from spatial_render import finish_spatial


HERE = Path(__file__).resolve().parent
LUMA = np.array([.2126, .7152, .0722])
SIDES = ('left', 'right')


def log_chroma(values):
    return np.log(values[..., (0, 2)]) - np.log(values[..., 1:2])


def statistics(rgb, areas):
    accepted = ((rgb >= 8) & (rgb <= 247)).all(axis=-1)
    result, counts = {}, {}
    for name in (f'{material}_{side}' for material in ('cheek', 'screen') for side in SIDES):
        valid = areas[name] & accepted
        counts[name] = int(valid.sum())
        if counts[name] >= 256:
            result[name] = np.median(log_chroma(linear(rgb[valid])), axis=0)
    return result, counts


def gain(observed, starting, *, relative=False):
    required = [f'{area}_{side}' for area in (('cheek', 'screen') if relative else ('cheek',)) for side in SIDES]
    if any(key not in observed or key not in starting for key in required):
        return None
    face = np.stack([observed[f'cheek_{side}'] - starting[f'cheek_{side}'] for side in SIDES])
    if relative:
        face -= np.stack([observed[f'screen_{side}'] - starting[f'screen_{side}'] for side in SIDES])
    return face


def render(original, alpha, fractions, offsets):
    if not offsets.any():
        return original.copy()
    frame = linear(original)
    subject = alpha > 0
    pixels = frame[subject]
    weights = fractions[subject]
    desired = offsets[0] + weights[:, None] * (offsets[1] - offsets[0])
    changed = pixels * np.exp(np.column_stack((desired[:, 0], np.zeros(len(desired)), desired[:, 1])))
    luma = pixels @ LUMA
    new_luma = changed @ LUMA
    changed *= np.divide(luma, new_luma, out=np.ones_like(luma), where=new_luma > 0)[:, None]
    delta = changed - pixels
    room = np.divide(1 - pixels, delta, out=np.full_like(delta, np.inf), where=delta > 0).min(axis=-1)
    weight = np.minimum(alpha[subject], room)
    result = pixels + weight[:, None] * delta
    np.testing.assert_allclose(result @ LUMA, luma, rtol=0, atol=1e-12)
    frame[subject] = result
    rendered = finish_spatial(original, display(frame), STRENGTH)
    np.testing.assert_array_equal(rendered[~subject], original[~subject])
    return rendered


def horizontal_fraction(areas):
    left = np.where(areas['cheek_left'])[1].mean()
    right = np.where(areas['cheek_right'])[1].mean()
    return np.clip((np.indices(areas['whole'].shape)[1] - left) / (right - left), 0, 1)


def controls():
    colors = np.array([[.18, .16, .14], [.54, .50, .48]])
    lamp = np.array([1.1, 1., .86])
    diff = log_chroma(colors[0] * lamp) - log_chroma(colors[1] * lamp)
    np.testing.assert_allclose(diff, log_chroma(colors[0]) - log_chroma(colors[1]), rtol=0, atol=1e-12)


def run(base, output, reverse):
    controls()
    archives = {key: (base / folder, checked_json(base / folder / 'results.json', identity))
                for key, (folder, identity) in CHANNELS.items()}
    manifest = read_manifest()
    boxes = frozen_json(HERE / 'gros-local-editor-cross-regions.json', REGIONS)
    cohort = {tag: row for tag, row in input_cases(base, archives, manifest).items() if tag.startswith('skin/')}
    if len(cohort) != 6:
        raise ValueError('Changed skin cohort')
    output.mkdir(parents=True)
    cases = {}
    for tag, case in sorted(cohort.items(), reverse=reverse):
        target_id, reference_id = tag.split('/')[1].split('-from-')
        original = checked_rgb(case.target.path, case.target.sha256)
        areas, alpha = areas_and_weight(boxes[target_id], boxes['screen'])
        reference_areas, _ = areas_and_weight(boxes[reference_id], boxes['screen'])
        fractions = horizontal_fraction(areas)
        baseline, target_counts = statistics(original, areas)
        refs = {role: checked_rgb(picture.path, picture.sha256) for role, picture in case.references.items()}
        measurements = {role: statistics(frame, reference_areas) for role, frame in refs.items()}
        observed = {role: value for role, (value, _) in measurements.items()}
        folder = output / tag
        folder.mkdir(parents=True)
        arms = {'13': {role: checked_rgb(picture.path, picture.sha256)
                       for role, picture in case.history['13'].items()}}
        offsets = {
            'absolute_face': {role: gain(value, baseline) for role, value in observed.items()},
            'relative_to_screen': {role: gain(value, baseline, relative=True) for role, value in observed.items()},
            'known_reference_pair': {role: gain(value, observed[role.split('-')[0] + '-off'], relative=True)
                                     for role, value in observed.items()},
        }
        hashes = {}
        for method, states in offsets.items():
            arms[method] = {
                role: arms['13'][role] if gains is None else render(original, alpha, fractions, gains)
                for role, gains in states.items()
            }
            hashes[method] = {role: save(folder / f'{method}-{role}.png', picture)
                              for role, picture in arms[method].items()}
        same = render(original, alpha, fractions, gain(baseline, baseline, relative=True))
        np.testing.assert_array_equal(same, original)
        identity = save(folder / 'same-target.png', same)
        score, expected = evaluate(tag, base, original, arms, manifest, archives)
        checks = {name: suite_checks('skin', rows) for name, rows in score.items()}
        old, chosen = checks['13'], checks['relative_to_screen']
        cases[tag] = {
            'ref_ids': {role: picture.sha256 for role, picture in case.references.items()},
            'hashes': hashes, 'same_target_sha256': identity,
            'support': {'target': target_counts, **{role: count for role, (_, count) in measurements.items()}},
            'pass': {name: all(area['passed'] for area in row.values()) and all(checks[name].values())
                     and all(value is not None for value in offsets.get(name, {}).values())
                     for name, row in score.items()},
            'scores': score, 'offsets': {name: {role: None if value is None else value.tolist()
                                              for role, value in rows.items()} for name, rows in offsets.items()},
            'against_13': {'gained': sorted(key for key in old if chosen[key] and not old[key]),
                           'lost': sorted(key for key in old if old[key] and not chosen[key])},
            'board': panel(folder / 'compare.png', {'target': {'original': original, 'expected': expected},
                                                   'reference': refs, **arms}),
        }
    cases = dict(sorted(cases.items()))
    totals = {name: sum(row['pass'][name] for row in cases.values()) for name in cases[next(iter(cases))]['pass']}
    json_to(output / 'results.json', {'strength': STRENGTH, 'regions_sha256': REGIONS, 'cases': cases,
                                      'counts': totals})
    print(totals, flush=True)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('base', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reverse', action='store_true')
    run(**vars(parser.parse_args()))
