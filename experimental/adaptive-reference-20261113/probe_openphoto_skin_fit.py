"""Evaluate OpenPhoto's native fit and face-skin guard on four known authored directions."""
from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
from pathlib import Path
import os
import subprocess
import sys
from time import monotonic

import numpy as np
from PIL import Image


REVISION = '87fbbd2df303613cb2585a5d855d26d73d6a110c'
ARMS = ('protected', 'no-skin-guard')
STATES = ('unchanged', 'authored')


def digest_file(path):
    return sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n',
                    encoding='utf-8', newline='\n')


def original_rgb(path):
    with Image.open(path) as image:
        return np.array(image.convert('RGB'))


def verify_origin(source, models, specs):
    if specs['commit'] != REVISION:
        raise ValueError('Use the preregistered OpenPhoto version.')
    for name, identity in specs['source'].items():
        data = (source / name).read_bytes()
        if sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() != identity['git_blob']:
            raise ValueError(f'{name} changed unexpectedly.')
    for name, item in specs['models'].items():
        if digest_file(models / name) != item['sha256']:
            raise ValueError(f'{name} changed unexpectedly.')


def run_native(settings, model_path, out, reverse):
    import cv2
    import imagecodecs
    import mediapipe
    import scipy
    from openphoto.analysis import LocalModels, analyze
    from openphoto.imaging import color_grade, convert, face_skin_mask, icc_profile, match_color, to_srgb

    cv2.setNumThreads(1)
    model = LocalModels(model_path)
    srgb = icc_profile('srgb')
    inputs = read_json(settings)
    out_rows = {}
    for name in sorted(inputs, reverse=reverse):
        case = inputs[name]
        original = original_rgb(Path(case['target']))
        target_analysis = analyze(original, model)
        target_masks = model.regions.copy()
        if model.errors or model.face is None or model.pose is None or model.skin is None:
            raise RuntimeError(f'Expected the three local landmark models: {model.errors}')
        target = convert(original, srgb)
        face = face_skin_mask(target.shape, target_analysis)
        rows = {}
        for state in sorted(case['references'], reverse=reverse):
            reference = original_rgb(Path(case['references'][state]))
            information = analyze(reference, model)
            if model.errors:
                raise RuntimeError(f'Reference analysis failed: {model.errors}')
            folder = out / name / state
            record = {'reference': digest_file(Path(case['references'][state])),
                      'shared_reference_regions': sorted(set(information['region_stats']) & set(target_masks)),
                      'arms': {}}
            for arm in ARMS:
                guard = face if arm == 'protected' else None
                fit = match_color(target, information['color_stats'], strength=1., skin=guard,
                                  target_regions=information['region_stats'], region_masks=target_masks)
                values = to_srgb(color_grade(target, fit, guard))
                if values.shape != target.shape or not np.isfinite(values).all():
                    raise ValueError(f'Unexpected colors from {name}/{state}/{arm}.')
                image = np.rint(values * 255).astype(np.uint8)
                path = folder / f'native-{arm}.png'
                Image.fromarray(image).save(path)
                record['arms'][arm] = {'sha256': digest_file(path), 'parameters': fit.model_dump()}
            rows[state] = record
        out_rows[name] = {
            'target': digest_file(Path(case['target'])),
            'face_count': len(target_analysis['faces']),
            'skin_coverage_over_07': float(np.mean(face > .7)),
            'states': rows,
        }
        print(f'{name}: finished the two arms and same-image control.', flush=True)
    write_json(out / 'native-results.json', {
        'versions': {'opencv': cv2.__version__, 'numpy': np.__version__, 'scipy': scipy.__version__,
                     'mediapipe': mediapipe.__version__, 'imagecodecs': imagecodecs.__version__},
        'cases': out_rows,
    })


def render_experiment(base, toolkit, model_path, out, reverse):
    from probe_authored_reference_original_axes import originals
    from probe_canon_authored_cross_scene import reference_pairs

    manifest = read_json(toolkit / 'manifest.json')
    source = toolkit / 'upstream'
    verify_origin(source, model_path, manifest)
    ensure_budget(toolkit, manifest)
    out.mkdir()
    images = originals(base)
    references = dict(reference_pairs(base))
    settings = {}
    for name in sorted(images):
        case = out / name
        case.mkdir()
        target = case / 'target.png'
        Image.fromarray(images[name]).save(target)
        states = {}
        for state, ref in {**references[name], 'identity': images[name]}.items():
            directory = case / state
            directory.mkdir()
            filename = directory / 'reference.png'
            Image.fromarray(ref).save(filename)
            states[state] = str(filename)
        settings[name] = {'target': str(target), 'references': states}
    settings_path = out / 'settings.json'
    write_json(settings_path, settings)

    env = dict(os.environ)
    python_paths = [
        str(toolkit / 'vendor'), str(source / 'src'), '.tools/DeepWB-audit/vendor',
        '.tools/ModFlows-audit/vendor', '.tools/StyleGallery-audit/vendor',
    ]
    env.update(PYTHONPATH=os.pathsep.join(python_paths), CUDA_VISIBLE_DEVICES='-1',
               OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    command = [sys.executable, '-X', 'utf8', str(Path(__file__).resolve()), '--native',
               str(settings_path), str(model_path), str(out)]
    if reverse:
        command.append('--reverse')
    with (out / 'native.log').open('wb') as log:
        subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=235)
    return manifest


def ensure_budget(toolkit, manifest):
    total = sum(path.stat().st_size for path in (toolkit / 'wheels').glob('*.whl'))
    total += sum(item['bytes'] for group in ('models', 'source') for item in manifest[group].values())
    if total > 160_000_000:
        raise ValueError('Experiment artifacts exceed the fixed download scope.')


def grade(base, out, sources):
    from probe_authored_portrait_axis_limits import MANIFESTS, cohort
    from probe_colour_density_ratio import evaluate
    from probe_signature_portrait_opposed_grades import passed_image
    from probe_target_mirror_chroma import panel
    from probe_warmth_development_workbench import STRENGTH
    from spatial_render import finish_spatial

    native = read_json(out / 'native-results.json')
    ratings, pictures = {}, {}
    for name, original, edited, baseline, regions, paired in cohort(base):
        expected = finish_spatial(original, edited, STRENGTH)
        receipt = native['cases'][name]['states']
        frames = {'13': baseline, 'full-pair': {'unchanged': original, 'authored': paired}}
        identity = {}
        rates = {}
        for arm in ARMS:
            frames[arm] = {}
            for state in (*STATES, 'identity'):
                path = out / name / state / f'native-{arm}.png'
                assert digest_file(path) == receipt[state]['arms'][arm]['sha256']
                graded = finish_spatial(original, original_rgb(path), STRENGTH)
                dest = out / name / state / f'{arm}.png'
                Image.fromarray(graded).save(dest)
                rates[f'{state}/{arm}'] = digest_file(dest)
                if state == 'identity':
                    identity[arm] = float(np.abs(graded.astype(np.int16) - original).mean())
                else:
                    frames[arm][state] = graded
        evaluations = {}
        for arm, values in frames.items():
            rows = evaluate(name, original, expected, values, regions)['regions']
            passes = {phase: passed_image(scores) for phase, scores in rows.items()}
            evaluations[arm] = {'scores': rows, 'passed': {**passes, 'joint': all(passes.values())}}
        if not evaluations['full-pair']['passed']['joint']:
            raise ValueError('The frozen positive control no longer passes.')
        ratings[name] = {'ratings': evaluations, 'identity_mae': identity, 'render_sha256': rates}
        for state in STATES:
            pictures[f'{name} / {state}'] = {
                **{arm: frames[arm][state] for arm in ARMS}, '13': frames['13'][state],
                'desired': original if state == 'unchanged' else expected,
            }
        print(name, {key: value['passed']['joint'] for key, value in evaluations.items()}, flush=True)
    total = {arm: sum(report['ratings'][arm]['passed']['joint'] for report in ratings.values())
             for arm in ('13', *ARMS, 'full-pair')}
    write_json(out / 'evidence.json', {
        'sources': sources, 'input_manifests': MANIFESTS, 'strength': STRENGTH, 'native': native,
        'total_joint_pass': total, 'cases': ratings, 'comparison_sha256': panel(out / 'comparison.png', pictures),
    })
    print('Joint pass:', total, flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument('--native', action='store_true')
    parser.add_argument('--reverse', action='store_true')
    args = parser.parse_args()
    if args.native and len(args.paths) == 3:
        run_native(*args.paths, args.reverse)
    elif not args.native and len(args.paths) == 4:
        base, toolkit, models, out = args.paths
        start = monotonic()
        manifest = render_experiment(base, toolkit, models, out.resolve(), args.reverse)
        grade(base, out, manifest)
        elapsed = monotonic() - start
        if elapsed > 300:
            raise TimeoutError(f'Full experiment took {elapsed:.1f}s, exceeding the 300s budget.')
        print(f'{elapsed:.2f} seconds', flush=True)
    else:
        parser.error('Pass base, toolkit, model directory and output (or --native with three paths).')


if __name__ == '__main__':
    main()
