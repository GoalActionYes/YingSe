"""Render and score native darktable color mapping XMPs through darktable-cli."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from probe_jianying_portrait_strength import SIZE, cheek_warmth, difference, digest, measure_responses, sample


TARGETS = {'cyan': '02-cyan-target.png', 'warm': '04-warm-target.png'}
REGION_BASELINE = {'left_screen': 9.93, 'right_screen': 5.07}
CLI_PROCESS = re.compile(r'process\s+CPU \[export\]\s+colormapping\s+')
MODULE_SWITCH = re.compile(r'(<rdf:li\b[^>]*darktable:operation="colormapping"[^>]*?darktable:enabled=")1(")')


def render(cli, tmp, image, xmp, dest, enabled, log_path):
    flags = [
        '--icc-type', 'srgb', '--apply-custom-presets', 'false', '--core',
        '--configdir', (tmp / 'config').as_posix(), '--cachedir', (tmp / 'cache').as_posix(),
        '--library', ':memory:', '--disable-opencl', '-t', '2', '-d', 'pipe',
        '--conf', 'write_sidecar_files=never', '--conf', 'plugins/imageio/format/png/bpp=8',
    ]
    output = tmp / dest.name
    command = [*(path.as_posix() for path in (cli, image, xmp, output)), *flags]
    result = subprocess.run(command, cwd=cli.parent, capture_output=True, timeout=35)
    log = (result.stdout + result.stderr).decode('utf-8', errors='replace')
    log_path.write_text(log, encoding='utf-8')
    if result.returncode or not output.exists() or bool(CLI_PROCESS.search(log)) != enabled:
        raise ValueError(f'No native output, or unexpected pipe state ({result.returncode}). See {log_path}.')
    with Image.open(output) as png:
        png.verify()
    with Image.open(output) as png:
        if png.mode != 'RGB' or png.size != SIZE or not png.info.get('icc_profile'):
            raise ValueError('Expected full-size RGB PNG with output ICC')
        png.load()
    copyfile(output, dest)
    return result.returncode


def native_exports(source, cli, out):
    result_codes = {}
    with TemporaryDirectory(prefix='yingse-native-mapping-') as directory:
        tmp = Path(directory)
        if not all(path.as_posix().isascii() for path in (tmp, cli)):
            raise ValueError('Use a short ASCII work folder and executable path.')
        for name in ('config', 'cache'):
            (tmp / name).mkdir()
        for filename in TARGETS.values():
            for name in (filename, filename + '.xmp'):
                copyfile(source / name, tmp / name)
        cyan = tmp / TARGETS['cyan']
        warm = tmp / TARGETS['warm']
        profiles = {name: tmp / f'{filename}.xmp' for name, filename in TARGETS.items()}
        for path in profiles.values():
            if len(MODULE_SWITCH.findall(path.read_text(encoding='utf-8'))) != 1:
                raise ValueError(f'{path.name} does not contain one enabled native color mapping.')
        bypass = tmp / 'bypass.xmp'
        disabled, count = MODULE_SWITCH.subn(r'\g<1>0\2', profiles['cyan'].read_text(encoding='utf-8'))
        assert count == 1
        bypass.write_text(disabled, encoding='utf-8')
        inputs = {'bypass': (cyan, bypass), 'cyan': (cyan, profiles['cyan']), 'warm': (warm, profiles['warm'])}
        for repeat, ordering in (('a', inputs), ('b', reversed(inputs))):
            for name in ordering:
                image, xmp = inputs[name]
                stem = f'{repeat}-{name}'
                result_codes[stem] = render(cli, tmp, image, xmp, out / f'{stem}.png', name != 'bypass',
                                            out / f'{stem}.log')
    return result_codes


def read_rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert('RGB'), dtype=np.uint8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('fixtures', 'cli', 'out'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    source = args.fixtures.resolve(strict=True)
    cli = args.cli.resolve(strict=True)
    out = args.out.resolve()
    if digest(source / TARGETS['cyan']) != digest(source / TARGETS['warm']):
        raise ValueError('Both target inputs must be the same original frame.')
    out.mkdir()
    result_codes = native_exports(source, cli, out)
    states = {}
    for name in ('bypass', 'cyan', 'warm'):
        first = out / f'a-{name}.png'
        second = out / f'b-{name}.png'
        rgb = read_rgb(first)
        np.testing.assert_array_equal(rgb, read_rgb(second))
        states[name] = {'sample': sample(first.read_bytes(), SIZE),
                        'rgb_sha256': sha256(rgb.tobytes()).hexdigest()}
    original = sample((source / TARGETS['cyan']).read_bytes(), SIZE)
    bypass_checks = difference(states['bypass']['sample'], original)
    assert all(abs(value['red_minus_blue']) < 2 for value in bypass_checks.values())
    responses = measure_responses(*(states[name]['sample'] for name in ('bypass', 'cyan', 'warm')))
    cooling = {key: -value['red_minus_blue'] for key, value in responses['cyan_vs_bypass'].items()}
    cheeks = (cooling['left_cheek'] + cooling['right_cheek']) / 2
    warmth = cheek_warmth(responses)
    warm_vs_original = difference(states['warm']['sample'], states['bypass']['sample'])
    checks = {
        'warmth': abs(warmth - 10.47) <= 2,
        'cheek_cooling': cheeks <= 35.21 * .75,
        'neutral_cooling': all(cooling[key] <= value for key, value in REGION_BASELINE.items()),
        'clipping': all(
            region['clipping'] <= .01
            for result in (responses['cyan_vs_bypass'], warm_vs_original)
            for region in result.values()
        ),
    }
    report = {
        'cli_sha256': digest(cli),
        'inputs': {path.name: digest(path) for path in sorted(source.glob('*.png*'))},
        'cli_exit_codes': result_codes,
        'rgb_sha256': {name: row['rgb_sha256'] for name, row in states.items()},
        'bypass_input_difference': bypass_checks,
        'responses': responses,
        'cheek_cooling': cheeks,
        'cheek_warmth': warmth,
        'checks': checks,
        'passed': all(checks.values()),
    }
    body = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    (out / 'evidence.json').write_text(body, encoding='utf-8', newline='\n')
    print(body)


if __name__ == '__main__':
    main()
