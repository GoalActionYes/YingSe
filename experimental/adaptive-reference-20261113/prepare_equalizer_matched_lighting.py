"""Render both authors' grades on archived SyncLight per-light captures."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import monotonic
from zipfile import ZipFile
import json
import re

from probe_darktable_author_color_equalizer import SOURCES, module, preset
from probe_darktable_embedded_history_replay import CLI_SHAS, render
from probe_target_mirror_chroma import digest, save
from render_rawtherapee_sky_pair import check


PROTOCOL = Path(__file__).with_name("equalizer-matched-light-recognition-protocol.md")
TRAIN = ("scene1", "scene22", "scene37")
HOLDOUT = ("scene25", "scene35")
LIGHTS = ("ambient", "lamp")
LABELS = ("off", "grass", "snow")
RAW = {
    "scene1": (
        "synclight-next-rooms-input",
        "85e44826ad53c1ec503a0d0c58485af048dc6a5a3cac9b1c83e41b78cb991d31",
        "d4fc6d426c80252d6844fe015967b503877a720c0d9ce26edd7fb3c7ab58cee7",
    ),
    "scene22": (
        "synclight-multi-room-input",
        "9116a56b74ecf95ff7c37e6dad9457c491486e11cf1733cdf29783337a68d9a7",
        "f5273f623f9f2829ce9392eb5db5c93db73fe704fc27c9cb3733574080afdf1c",
    ),
    "scene37": (
        "synclight-multi-room-input",
        "7fe30cfb1af92183f296b6f2a5fc9bb7fd313b3685fe507eb30a35d7bfc7a35b",
        "56baae1f3c1822bba9611acad960a7d7b4d49b804f42320f2931b5f6357a92e2",
    ),
    "scene25": (
        "synclight-real-pixel-input/raw",
        "e04844e21f0f4ab86d82ef9c1fabbfebe8c309d73656641d2025dc14e3f775fb",
        "12e0dc0c1209b8f3a85d96308d68f714daa4987eaa9bd84d302cdbaf86066a7d",
    ),
    "scene35": (
        "synclight-real-pixel-input/raw",
        "780001c19fc0ab525dbd9728a59fe24e26c32424c15fdfdd4d81f42a34fa383e",
        "457b625a9f4bbfa1d5af821177f4c08c8ca08b3f700f002a5264c3b0f1ad3f90",
    ),
}
AUTHOR = {"grass": "DSC09067", "snow": "DSC01834-2"}


def frozen_presets(base):
    def load(name):
        folder = base / "darktable-info-equalizer-source-20261205"
        path = folder / f"{name}.zip"
        check(path, SOURCES[name][0])
        with ZipFile(path) as archive:
            _, params, blend, _ = module(archive.read(f"{name}.ARW.xmp"))
        return params, blend
    choices = {key: load(name) for key, name in AUTHOR.items()}
    return {label: preset(*choices["snow" if label == "off" else label], label != "off") for label in LABELS}


def develop(base, cli, out, reverse):
    start = monotonic()
    if not all(path.is_absolute() and str(path).isascii() for path in (base, cli, out)):
        raise ValueError("Native decoding requires absolute ASCII paths")
    check(cli, CLI_SHAS["5.6.2"])
    settings = frozen_presets(base)
    inputs = {}
    for room, (directory, ambient, lamp) in RAW.items():
        for key, filename, expected in zip(LIGHTS, ("0_ambient", "1_camvis"), (ambient, lamp), strict=True):
            path = base / directory / f"{room}_1_{filename}.DNG"
            check(path, expected)
            inputs[room, key] = path
    out.mkdir()
    jobs = [(scene, lighting, label) for scene in RAW for lighting in LIGHTS for label in LABELS]

    def render_one(scene, lighting, label):
        name = f"{scene}-{lighting}-{label}"
        workspace = out / name
        frame, receipt = render(cli, inputs[scene, lighting], settings[label], workspace)
        output = (workspace / "cli.log").read_text(encoding="utf-8", errors="replace")
        active = bool(re.search(r"process\s+CPU \[export\]\s+colorequal\b", output))
        if frame is None or active != (label != "off"):
            raise RuntimeError(f"Native state incorrect: {name}: {receipt}")
        return name, dict(receipt, sha256=save(out / f"{name}.png", frame),
                          size=list(frame.shape), active=active)

    entries = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        tasks = [executor.submit(render_one, *job) for job in (reversed(jobs) if reverse else jobs)]
        for task in as_completed(tasks, timeout=600):
            name, entry = task.result()
            entries[name] = entry
            print(name, flush=True)
    notes = {"protocol": digest(PROTOCOL), "train": TRAIN, "holdout": HOLDOUT,
             "raw": RAW, "author": {label: SOURCES[key][0] for label,key in AUTHOR.items()}, "outputs": entries}
    (out / "manifest.json").write_text(json.dumps(notes, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"Native development {monotonic() - start:.2f}s", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("cli", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    develop(**vars(parser.parse_args()))
