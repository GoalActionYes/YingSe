"""Replay one authored local channel-mixer instance from a public darktable sidecar."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

from probe_playraw_mixed_light_skin import export


PROTOCOL = Path(__file__).with_name("pixls-mixed-light-mask-admission-protocol.md")
RAW_SHA = "df64ce123bb9e3358e2181c5f18fe46fd3ca383d85025b69d75ba87c483a4e03"
XMP_SHA = "ed2a35245ffee5ffc1b2de6e408aeef5e47da62ec9892571a348b7540ffabf5d"
DARKTABLE = "{http://darktable.sf.net/}"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def disable_local(source):
    nodes = [row for row in ET.fromstring(source).iter()
             if row.get(DARKTABLE + "num") in ("13", "14")]
    first, local = nodes
    assert all(row.get(DARKTABLE + "operation") == "channelmixer" for row in nodes)
    assert first.get(DARKTABLE + "multi_priority") == "0"
    assert local.get(DARKTABLE + "multi_priority") == "2"
    rows = [match for match in re.finditer(rb"<rdf:li\s+[^>]*>", source)
            if b'darktable:num="14"' in match[0]]
    row, = rows
    active = b'darktable:enabled="1"'
    assert row[0].count(active) == 1
    output = source[:row.start()] + row[0].replace(active, b'darktable:enabled="0"') + source[row.end():]
    assert sum(left != right for left, right in zip(source, output, strict=True)) == 1
    return output


def read(path):
    with Image.open(path) as image:
        assert image.mode == "RGB" and max(image.size) == 1024 and image.info.get("icc_profile")
        photo = np.array(image)
        pages = []
        for index in range(1, image.n_frames):
            image.seek(index)
            name = str(image.tag_v2.get(285, ""))
            try:
                name = name.encode("latin1").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
            mask = np.array(image)
            if mask.ndim == 3:
                assert np.array_equal(mask, np.repeat(mask[..., :1], 3, axis=-1))
                mask = mask[..., 0]
            assert mask.dtype == np.uint8 and mask.shape == photo.shape[:2]
            pages.append((name, mask))
    return photo, pages


def mask_pages(pages):
    return Counter((name, sha256(mask.tobytes()).hexdigest()) for name, mask in pages)


def run(raw, author, cli, out, reverse):
    assert digest(raw) == RAW_SHA and digest(author) == XMP_SHA
    paths = [path.absolute() for path in (raw, author, cli, out)]
    if not all(path.as_posix().isascii() for path in paths):
        raise ValueError("Use absolute ASCII paths for darktable")
    raw, author, cli, out = paths
    out.mkdir()
    off = out / "off.xmp"
    off.write_bytes(disable_local(author.read_bytes()))
    inputs = {"off": off, "on": author}
    images, pages = {}, {}
    for label in (reversed(inputs) if reverse else inputs):
        dest = export(cli, raw, inputs[label], out, label, True)
        images[label], pages[label] = read(dest)
    assert images["on"].shape == images["off"].shape

    after, before = mask_pages(pages["on"]), mask_pages(pages["off"])
    new_pages = after - before
    metadata = {"off": [name for name, _ in pages["off"]], "on": [name for name, _ in pages["on"]],
                "changed_masks": [{"name": name, "pixels_sha256": sha} for name, sha in new_pages.elements()]}
    result = {"protocol_sha256": digest(PROTOCOL), "raw_sha256": RAW_SHA, "sidecar_sha256": XMP_SHA,
              "off_sha256": digest(off), "cli_sha256": digest(cli), "image_shape": images["on"].shape,
              "pages": metadata}
    for label, photo in images.items():
        Image.fromarray(photo).save(out / f"{label}.png")
    result["outputs"] = {label: digest(out / f"{label}.png") for label in ("off", "on")}
    result["admitted"] = False
    if sum(new_pages.values()) == 1 and not before - after:
        (identity,) = list(new_pages)
        mask = next(mask for name, mask in pages["on"] if (name, sha256(mask.tobytes()).hexdigest()) == identity)
        Image.fromarray(mask).save(out / "author-mask.png")
        delta = images["on"].astype(float) - images["off"]
        luma = delta @ np.array([.2126, .7152, .0722])
        chroma = np.abs(delta[..., [0, 2]] - luma[..., None]).mean(axis=-1)
        zones = {"inside": mask >= 204, "outside": mask == 0}
        values = {}
        for label, zone in zones.items():
            n = int(zone.sum())
            values[label] = {"pixels": n, "median": float(np.median(chroma[zone])) if n else None,
                             "p95": float(np.percentile(chroma[zone], 95)) if n else None,
                             "median_rgb_delta": np.median(delta[zone], axis=0).tolist() if n else None}
        result["measurements"] = values
        result["admitted"] = bool(values["inside"]["pixels"] >= 256 and values["outside"]["pixels"] >= 256
                                  and values["inside"]["median"] >= 3 and values["outside"]["p95"] <= 1)
        result["outputs"]["mask"] = digest(out / "author-mask.png")
    (out / "evidence.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("raw", "author", "cli", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
