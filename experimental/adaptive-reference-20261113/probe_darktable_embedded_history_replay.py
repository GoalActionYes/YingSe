"""Render one known RAW using the history actually embedded in published JPEGs."""

from argparse import ArgumentParser
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

from audit_variable_lighting_author_warmth import standard_xmp
from probe_portrait_published_edits import diagnose_alignment, history
from probe_target_mirror_chroma import digest, json_to, panel, save
from probe_warmer_author_choice import access, embedded_match
from render_rawtherapee_sky_pair import check
from triplet_color import to_srgb


CLI_SHAS = {
    "5.4.1": "3b0883da74c21d7deb83de8cc60a1d496d87b67c6f4b7d38c9c86a6f9aaaaacb",
    "5.6.2": "3898eada14544a1ba7c146f60f2e7b9815079983399665e8f1b1fde5c4f0fec5",
}
RAW_SHA = "3b86ca1cb99687a76266010619ec9d21a945ffc0551ef550f9e74ac3396f8e77"
REGIONS = {"cheek_left": (.42, .31, .48, .35), "cheek_right": (.63, .35, .69, .39),
           "light_sleeve": (.16, .75, .25, .81), "dark_background": (.06, .29, .15, .38)}


def pixels(path, size=None):
    with Image.open(path) as image:
        converted, _ = to_srgb(image)
        if size is not None and converted.size != size:
            converted = converted.resize(size, Image.Resampling.LANCZOS)
        return np.asarray(converted)


def render(cli, raw, settings, folder):
    folder.mkdir()
    for name in ("config", "cache"):
        (folder / name).mkdir()
    xmp = folder / "settings.xmp"
    xmp.write_bytes(settings)
    dest = folder / "native.png"
    flags = ["--width", "1024", "--height", "1024", "--hq", "true", "--apply-custom-presets", "false",
             "--icc-type", "srgb", "--core", "--configdir", str(folder / "config"),
             "--cachedir", str(folder / "cache"), "--library", ":memory:", "--disable-opencl", "-t", "2", "-d", "pipe",
             "--conf", "write_sidecar_files=never", "--conf", "plugins/imageio/format/png/bpp=8"]
    log_name = folder / "cli.log"
    receipt = {"settings_sha256": digest(xmp)}
    try:
        with log_name.open("wb") as log:
            result = subprocess.run([*(path.as_posix() for path in (cli, raw, xmp, dest)), *flags],
                                    stdout=log, stderr=subprocess.STDOUT, cwd=cli.parent, timeout=240, check=False)
        receipt.update(exit_code=f"0x{result.returncode & 0xffffffff:08X}", rendered=result.returncode == 0 and dest.is_file())
    except subprocess.TimeoutExpired:
        receipt.update(exit_code="timeout", rendered=False)
    image = pixels(dest) if receipt["rendered"] else None
    return image, receipt


def measure(frame, before):
    change = frame.astype(np.int16) - before.astype(np.int16)
    h, w = before.shape[:2]
    areas = {"whole": change}
    for name, (x0, y0, x1, y1) in REGIONS.items():
        areas[name] = change[round(y0*h):round(y1*h), round(x0*w):round(x1*w)]
    return {name: {"mae": float(np.abs(area).mean()), "red_minus_blue": float(np.median(area[..., 0] - area[..., 2]))}
            for name, area in areas.items()}


def switch_off(packet, operation="colorbalancergb"):
    marker = f'darktable:operation="{operation}"'.encode("ascii")
    module = [record for record in re.findall(rb"<rdf:li\b[^>]*>", packet, re.DOTALL)
              if marker in record and b'darktable:enabled="1"' in record]
    if len(module) != 1:
        raise ValueError(f"Expected exactly one enabled {operation} record")
    active, = module
    changed = packet.replace(active, active.replace(b'darktable:enabled="1"', b'darktable:enabled="0"'), 1)
    if sum(a != b for a, b in zip(packet, changed, strict=True)) != 1:
        raise ValueError("Expected one modified byte")
    return changed


def run(base, cli, output, reverse, renderer="5.4.1"):
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, output)):
        raise ValueError("Use absolute ASCII CLI paths")
    source = base / "warmer-author-choice-source"
    raw = base / "pixls-creator-gold200-source-a/statue.NEF"
    access(source)
    check(raw, RAW_SHA)
    cli_sha = CLI_SHAS[renderer]
    check(cli, cli_sha)
    output.mkdir()
    rejected = {name: embedded_match((source / f"warm-{name}.jpg").read_bytes(),
                                     history((source / f"warm-{name}.xmp").read_bytes()))["status"]
                for name in ("base", "edit")}
    if set(rejected.values()) != {"no-edit-history"}:
        raise ValueError("Expected author files without embedded history to be rejected")
    receipt = {"raw_sha256": RAW_SHA, "cli_sha256": cli_sha, "negative_controls": rejected, "cases": {}}
    boards = {}
    for name in (["simple", "complex"] if reverse else ["complex", "simple"]):
        jpeg = source / f"portrait-{name}.jpg"
        original = jpeg.read_bytes()
        packet, _, _ = standard_xmp(original)
        sidecar = (source / f"portrait-{name}.xmp").read_bytes()
        comparisons = embedded_match(original, history(sidecar))
        if comparisons["status"] != "match":
            raise ValueError("Embedded settings no longer match the known author sidecar")
        case = {"jpeg_sha256": digest(jpeg), "structure_match": True, "renders": {}}
        receipt["cases"][name] = case
        frame = {}
        for arm, settings in (("embedded", packet), ("sidecar", sidecar)):
            frame[arm], case["renders"][arm] = render(cli, raw, settings, output / f"{name}-{arm}")
            if frame[arm] is None:
                json_to(output / "evidence.json", receipt)
                print(name, arm, case["renders"][arm]["exit_code"], flush=True)
                return
            case["renders"][arm]["png_sha256"] = save(output / f"{name}-{arm}.png", frame[arm])
        size = frame["embedded"].shape[1::-1]
        with Image.open(jpeg) as image:
            ideal = tuple(round(1024 * n / max(image.size)) for n in image.size)
        valid_size = max(size) == 1024 and max(abs(a-b) for a, b in zip(size, ideal, strict=True)) <= 1
        published = pixels(jpeg, size)
        aligned = diagnose_alignment(frame["embedded"], published)
        case.update(equal=np.array_equal(frame["embedded"], frame["sidecar"]), aligned=aligned,
                    valid_size=valid_size, regions=measure(frame["embedded"], published))
        case["faithful"] = bool(case["equal"] and valid_size and aligned["gradient_cosine"] >= .97
                                and all(region["mae"] <= 3 for region in case["regions"].values()))
        boards[name] = {"published": published, **frame}
    if all(case["faithful"] for case in receipt["cases"].values()):
        packet, _, _ = standard_xmp((source / "portrait-simple.jpg").read_bytes())
        off, change = render(cli, raw, switch_off(packet), output / "simple-off")
        receipt["balance_off"] = change
        if off is not None:
            change["regions"] = measure(boards["simple"]["embedded"], off)
            change["png_sha256"] = save(output / "simple-off.png", off)
            boards["simple"]["balance off"] = off
    receipt["board_sha256"] = panel(output / "compare.png", dict(sorted(boards.items())))
    json_to(output / "evidence.json", receipt)
    print({name: (case["equal"], case["faithful"]) for name, case in receipt["cases"].items()}, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--renderer", choices=tuple(CLI_SHAS), default="5.4.1")
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    run(args.base.absolute(), args.cli.absolute(), args.output.absolute(), args.reverse, args.renderer)
