"""Compare direct single-module replay with its display-domain delta on trusted PNGs."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from time import monotonic

import numpy as np
from PIL import Image

from probe_darktable_author_color_equalizer import REGION_FILE, module, preset
from probe_darktable_embedded_history_replay import CLI_SHAS, pixels, render
from probe_darktable_info_balance import output_metrics
from probe_equalizer_crossed_capture import regions
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from render_rawtherapee_sky_pair import check
from spatial_render import finish_spatial
from probe_warmth_development_workbench import STRENGTH


PROTOCOL = Path(__file__).with_name("equalizer-embedded-delta-protocol.md")
SOURCES = {
    "grass": ("equalizer-grass-crossed-native-20261205-a",
              "3fc985f5c1e75c4ab823d61017e2a396a20a89e4eb1efcc7b02bbb082c45e792"),
    "snow": ("equalizer-crossed-capture-native-20261205-a",
             "3a28817d180fdf71a4f9aa49d369f21fd4ab085970dabfe5135a0ab07f2d3768"),
}
NATIVE_HASHES = {
    ("grass", "copyroom"): ("7804b4ebb7688f07421a06d0cc021240f04e2be4463b55e0032a7b2487af3aea",
                            "fb6377bbbc3ec9e32a879f3074b39d4778622cf70ccf2fd8ef8275876401d5f6"),
    ("grass", "living"): ("5d67e7b7ccd3867dc01bcf0ba81d7d08c5a53f3012ee893c982d3ce9478dada8",
                          "01aa82433d36b2e3518569de93afb81ecdbc627a255937955249a6fd52d08ff2"),
    ("snow", "copyroom"): ("7f32f93cf22127b41413fc362698df5038c5cbd0f71901adda78d1ba0dce71a7",
                           "0e272f64226608dfcbd5209e257c44d8b5c668eed8416cd125497c3cfda76367"),
    ("snow", "living"): ("6df7b0a856b6e031a40cb38bd90e01de90c793d8d23b2aaf1e90035e45ababd1",
                         "2f3a33a491d8d919e5605f23629fdec5c3d2fd51d24463a501b9b747ee1f69da"),
}
HOME_ARCHIVE = "darktable-info-equalizer-20261205-recovered"
HOME_RECEIPT = "355afb7c34ecfc26ff36a3118b09c5575b258341787220f8a8bc67404c38393d"
TARGETS = ("copyroom-0", "copyroom-4", "living-0", "living-4", "home")


def read_operation(path):
    with Image.open(path) as image:
        packet = image.info.get("XML:com.adobe.xmp")
    if packet is None:
        return None, None
    _, params, blend, state = module(packet.encode() if isinstance(packet, str) else packet)
    return (params, blend) if state["final_enabled"] else None, (params, blend)


def read_sources(base, out, manifests):
    settings, records = {}, {}
    for (family, room), hashes in NATIVE_HASHES.items():
        rows = {}
        for state, sha in zip(("off", "on"), hashes, strict=True):
            role = f"{room}-0-{state}"
            root = base / SOURCES[family][0]
            path = root / role / "native.png"
            check(path, sha)
            reference = checked_rgb(root / f"{role}.png", manifests[family]["outputs"][role]["sha256"])
            np.testing.assert_array_equal(pixels(path), reference)
            active, operation = read_operation(path)
            if bool(active) != (state == "on"):
                raise RuntimeError(f"Wrong operation state in {role}")
            rows[state] = operation
        if rows["off"] != rows["on"]:
            raise RuntimeError("Changed preset between original and edit")
        stripped = out / f"{family}-{room}-no-history.png"
        save(stripped, reference)
        if read_operation(stripped) != (None, None):
            raise RuntimeError("A PNG without history was admitted")
        np.testing.assert_array_equal(pixels(stripped), reference)
        settings[family, room] = rows["on"]
        records[f"{family}-{room}"] = {"source_sha256": hashes, "off_rejected": True,
                                      "stripped_sha256": digest(stripped), "stripped_rejected": True}
    for family in SOURCES:
        if settings[family, "copyroom"] != settings[family, "living"]:
            raise RuntimeError(f"Expected a single frozen preset for {family}")
    return settings, records


def checked_native(cli, source, settings, work, enabled):
    image, receipt = render(cli, source, settings, work)
    log = (work / "cli.log").read_text(encoding="utf-8", errors="replace")
    active = bool(re.search(r"process\s+CPU \[export\]\s+colorequal\b", log))
    if image is None or active != enabled:
        raise RuntimeError(f"Could not verify native render {work}: {receipt['exit_code']}, active={active}")
    return image, {**receipt, "module_active": active}


def replay_target(cli, source, original, settings, out, reverse):
    keys = ("off", "grass", "snow")
    results = {}
    for arm in reversed(keys) if reverse else keys:
        enabled = arm != "off"
        data = settings[arm if enabled else "grass"]
        results[arm] = checked_native(cli, source, preset(*data, enabled), out / arm, enabled)
        if results[arm][0].shape != original.shape:
            raise RuntimeError(f"Native render resized {source}")
    native_off = results["off"][0]
    arms = {}
    for family in ("grass", "snow"):
        native_on = results[family][0]
        corrected = original.astype(np.int16) + native_on.astype(np.int16) - native_off.astype(np.int16)
        arms[family] = {
            "direct": {"off": finish_spatial(original, native_off, STRENGTH),
                       "on": finish_spatial(original, native_on, STRENGTH)},
            "delta": {"off": original, "on": finish_spatial(original, np.clip(corrected, 0, 255).astype(np.uint8),
                                                              STRENGTH)},
            "clipped_fraction": float(((corrected < 0) | (corrected > 255)).any(axis=2).mean()),
        }
    return arms, {key: receipt for key, (_, receipt) in results.items()}


def run(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Use absolute ASCII paths for darktable")
    check(cli, CLI_SHAS["5.6.2"])
    manifests = {family: checked_json(base / folder / "native-results.json", sha)
                 for family, (folder, sha) in SOURCES.items()}
    home = checked_json(base / HOME_ARCHIVE / "results.json", HOME_RECEIPT)
    out.mkdir()
    settings, ref_receipts = read_sources(base, out, manifests)
    order = tuple(reversed(TARGETS)) if reverse else TARGETS
    originals = {}
    for name in order:
        off = f"{name}-off"
        if name == "home":
            path, sha = base / HOME_ARCHIVE / "native" / f"{off}.png", home["native"][off]["sha256"]
        else:
            path = base / SOURCES["grass"][0] / f"{off}.png"
            sha = manifests["grass"]["outputs"][off]["sha256"]
            if sha != manifests["snow"]["outputs"][off]["sha256"]:
                raise RuntimeError(f"Original differed between presets for {name}")
        originals[name] = checked_rgb(path, sha)
        # Provide a fresh PNG with only target pixels to the runtime.
        save(out / f"{name}-input.png", originals[name])
        (out / name).mkdir()
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = {}
        for name in order:
            donor = "living" if name.startswith("copyroom") else "copyroom"
            presets = {family: settings[family, donor] for family in SOURCES}
            jobs[name] = workers.submit(replay_target, cli, out / f"{name}-input.png", originals[name],
                                        presets, out / name, reverse)
        results = {key: jobs[key].result() for key in order}

    scores, boards = {}, {}
    for name in order:
        original = originals[name]
        predictions, native = results[name]
        for family, (folder, _) in SOURCES.items():
            if name == "home":
                role = "home-from-first" if family == "grass" else "home-from-second"
                answer = checked_rgb(base / HOME_ARCHIVE / "native" / f"{role}.png",
                                     home["native"][role]["sha256"])
            else:
                role = f"{name}-on"
                answer = checked_rgb(base / folder / f"{role}.png", manifests[family]["outputs"][role]["sha256"])
            expected = finish_spatial(original, answer, STRENGTH)
            bounds = json.loads(REGION_FILE.read_bytes())["home"] if name == "home" else {}
            areas = regions(original, expected, bounds)
            case = f"{name}-{family}"
            arms = {arm: predictions[family][arm] for arm in ("direct", "delta")}
            changes = int(areas["edited"].sum())
            hashes = {arm: {state: save(out / f"{case}-{arm}-{state}.png", frame)
                            for state, frame in pairs.items()} for arm, pairs in arms.items()}
            scores[case] = {
                "edit_pixels": changes, "scored_edit": changes >= 64,
                "native": {state: native[state] for state in ("off", family)},
                "expected": save(out / f"{case}-expected.png", expected),
                "output": hashes,
                "clipped_fraction": predictions[family]["clipped_fraction"],
                "scores": {arm: output_metrics(original, expected, frames, areas) for arm, frames in arms.items()},
            }
            boards[case] = {"target": original, "direct": arms["direct"]["on"],
                            "delta": arms["delta"]["on"], "native answer": expected}
            print(case, changes, {arm: score["joint"] for arm, score in scores[case]["scores"].items()}, flush=True)

    receipt = {"protocol": digest(PROTOCOL), "script": digest(Path(__file__)), "reference": ref_receipts,
               "sources": {**{family: sha for family, (_, sha) in SOURCES.items()}, "home": HOME_RECEIPT},
               "renderer": CLI_SHAS["5.6.2"], "strength": STRENGTH, "cases": scores,
               "board": panel(out / "compare.png", dict(sorted(boards.items())))}
    (out / "results.json").write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    elapsed = monotonic() - start
    print(f"Run took {elapsed:.2f}s", flush=True)
    if elapsed > 480:
        raise TimeoutError("Exceeded fixed run budget")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "cli", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
