"""Verify and isolate the author-added global Color Balance RGB on a published snow scene."""
from argparse import ArgumentParser
from hashlib import sha1, sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
from time import monotonic
from xml.etree import ElementTree

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from audit_playraw_sky_xmp import DERIVED, DT, RDF
from audit_variable_lighting_author_warmth import compare, latest_history, standard_xmp
from triplet_color import to_srgb


INPUTS = {
    "technical.xmp": (10371, "51f8ccd96401be7cb2986f4565482eb503b1b26e8edfcbf5cea5c600d0c6d24a"),
    "warm.xmp": (14671, "0f89c8c88785140ce60b821b2ee2e9eb46e73b3951cab98dd439437c457f496d"),
    "technical.jpg": (347240, "90040115c158c09963416c989055376c62679095d05fd3c432cabb520e612425"),
    "warm.jpg": (326870, "7fc5024d1a5d7215e1db6e79ace011841310f3f1de5f2cede79e324e6ff5a0f6"),
}
RAW = (14251684, "21745d8d8f8d679a64d230ca7ba70177ea75a607")
CLI_SHA = "3b0883da74c21d7deb83de8cc60a1d496d87b67c6f4b7d38c9c86a6f9aaaaacb"
SIZE = (1440, 1080)
WANTED = "colorbalancergb/1"
COMMON = {"colorbalancergb/0", "channelmixerrgb/0", "agx/0"}
ADD = {"colorbalancergb/1", "denoiseprofile/0", "diffuse/0"}
BOXES = {"lit_ridge": (153,486,226,514), "foreground_snow": (1060,855,1300,920),
         "lit_rock": (830,617,878,653), "sky": (930,215,1130,340)}
LUMA = np.array([.2126, .7152, .0722])


def sha(data):
    return sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def description(data):
    root = ElementTree.fromstring(data.rstrip(b"\0"))
    row, = (node for node in root.iter(RDF+"Description") if DT+"history_end" in node.attrib)
    return row


def order(row):
    fields = row.get(DT+"iop_order_list")
    return dict(version=row.get(DT+"iop_order_version"), explicit=bool(fields),
                sha256=sha(fields.encode()) if fields else None)


def rgb_bytes(data, image_format, *, expected_size=SIZE):
    with Image.open(io.BytesIO(data)) as opened:
        if opened.format != image_format or opened.size != expected_size or not opened.info.get("icc_profile"):
            raise ValueError("Unexpected public or rendered image encoding or dimensions")
        profile = opened.info["icc_profile"]
        if image_format == "TIFF" and tuple(opened.tag_v2[258]) != (8, 8, 8):
            raise ValueError("Output must be an RGB8 TIFF")
        image, info = to_srgb(opened)
    info["icc_sha256"] = sha(profile)
    return np.asarray(image), info


def audit_sources(source):
    entries = {key: (source/key).read_bytes() for key in INPUTS}
    for name, (length, identity) in INPUTS.items():
        if len(entries[name]) != length or sha(entries[name]) != identity:
            raise ValueError(f"Published source changed: {name}")
    histories, audit, published = {}, {}, {}
    for name in ("technical", "warm"):
        xmp, jpg = entries[name+".xmp"], entries[name+".jpg"]
        rendered_xmp, _, _ = standard_xmp(jpg)
        sidecar, embed = description(xmp), description(rendered_xmp)
        provenance = "(54269) 141221_164425-cg-orig.orf"
        if any(node.get(DERIVED) != provenance for node in (sidecar, embed)):
            raise ValueError("XMP does not identify the author RAW")
        archive, embedded = latest_history(xmp), latest_history(rendered_xmp)
        if compare(archive, embedded) != {"changed_instances": {}, "mask_history_equal": True}:
            raise ValueError("Published JPEG and sidecar histories diverged")
        if order(sidecar) != order(embed):
            raise ValueError("Published JPEG and sidecar module order differs")
        published[name], profile = rgb_bytes(jpg, "JPEG")
        histories[name] = archive
        audit[name] = dict(archive[0], embedded_xmp_sha256=sha(rendered_xmp), jpeg_sha256=sha(jpg),
                           order=order(sidecar), source_profile=profile)
    differences = compare(histories["technical"], histories["warm"])
    if differences != dict(changed_instances={name: ["added"] for name in ADD}, mask_history_equal=True):
        raise ValueError("Published endpoints do not differ by the registered instances")
    warm = histories["warm"][1]
    if (any(not warm[key]["enabled"] for key in ADD|COMMON) or warm[WANTED]["mask_mode"] != 0
            or warm[WANTED]["step"] != 23 or histories["warm"][0]["mask_records"] != 0):
        raise ValueError("Author-added instance is not the expected active global edit")
    return entries, published, dict(variants=audit, difference=differences, added={key:warm[key] for key in sorted(ADD)})


def disable_added(source):
    matches = [tag for tag in re.finditer(rb"<rdf:li\s+[^>]*>", source)
               if b'darktable:num="23"' in tag[0] and b'darktable:operation="colorbalancergb"' in tag[0]]
    match, = matches
    if b'darktable:multi_priority="1"' not in match[0] or match[0].count(b'darktable:enabled="1"') != 1:
        raise ValueError("Cannot identify a single added active edit")
    off = source[:match.start()] + match[0].replace(b'darktable:enabled="1"', b'darktable:enabled="0"') + source[match.end():]
    mismatch = [i for i, (a, b) in enumerate(zip(source, off, strict=True)) if a != b]
    if len(mismatch) != 1 or compare(latest_history(source), latest_history(off)) != {
            "changed_instances": {WANTED: ["enabled"]}, "mask_history_equal": True}:
        raise ValueError("Derived state changed more than the added color edit")
    return off, mismatch[0]


def render(raw, cli, out, profile, limit, *, opencl=False, shared_cache=None, output_size=SIZE):
    out.mkdir()
    sidecar = out/"settings.xmp"
    sidecar.write_bytes(profile)
    config, dest = out/"config", out/"render.tif"
    cache = shared_cache if shared_cache is not None else out/"cache"
    config.mkdir()
    cache.mkdir(exist_ok=shared_cache is not None)
    environment = {key: val for key,val in os.environ.items() if key not in ("OMP_NUM_THREADS","OMP_THREAD_LIMIT")}
    args = [cli.as_posix(), raw.as_posix(), sidecar.as_posix(), dest.as_posix(),
            "--width", str(max(output_size)), "--height", str(max(output_size)), "--hq", "true", "--apply-custom-presets", "false",
            "--export_masks", "false", "--icc-type", "srgb", "--core",
            "--configdir", config.as_posix(), "--cachedir", cache.as_posix(), "-t", "2",
            "--conf", "write_sidecar_files=never", "--conf", "plugins/imageio/format/tiff/bpp=8"]
    args.extend(["-d", "opencl", "-d", "pipe", "--conf", "opencl=TRUE"] if opencl else ["--disable-opencl"])
    log_path = out/"editor.log"
    with log_path.open("wb") as log:
        subprocess.run(args, cwd=cli.parent, env=environment, stdout=log, stderr=subprocess.STDOUT, check=True,
                       timeout=max(1,limit-monotonic()))
    rgb, profile_info = rgb_bytes(dest.read_bytes(), "TIFF", expected_size=output_size)
    image = Image.fromarray(rgb)
    path = out/"render.png"
    image.save(path)
    receipt = dict(sha256=sha(path.read_bytes()), pixels_sha256=sha(rgb.tobytes()), profile=profile_info)
    if opencl:
        log = log_path.read_bytes()
        demosaic = [line.strip() for line in log.decode("utf-8", errors="replace").splitlines()
                    if re.search(r"\bCL\d+ \[export\]\s+demosaic\s", line)]
        if not demosaic:
            raise ValueError("Export log does not confirm GPU demosaicing")
        receipt.update(log_sha256=sha(log), gpu_demosaic=demosaic)
    return rgb, receipt


def gradient_match(first, second):
    gray = [np.asarray(Image.fromarray(rgb).convert("L").resize((360,270),Image.Resampling.BOX), float)
            for rgb in (first, second)]
    gradients = [np.concatenate((np.diff(img, axis=1).ravel(), np.diff(img, axis=0).ravel())) for img in gray]
    x,y = gradients
    return dict(gradient=float(np.corrcoef(x,y)[0,1]),
                mean_abs_error=float(np.abs(first.astype(np.int16)-second).mean()))


def summarize(before, after):
    delta = after.astype(np.int16)-before
    boxes = {name: np.s_[y0:y1, x0:x1] for name,(x0,y0,x1,y1) in BOXES.items()}
    rows = {}
    for name, area in dict(whole=np.s_[:,:],**boxes).items():
        change = delta[area]
        median = np.median(change,axis=(0,1))
        rows[name] = dict(mae=float(np.abs(change).mean()), median_rgb=median.tolist(),
                          red_minus_blue=float(np.median(change[...,0]-change[...,2])),
                          luma=float(np.median(change@LUMA)), changed_px=int(np.any(change!=0,axis=-1).sum()))
    return rows


def board(path, published, rendered):
    tiles = (("Technical WB / published", published["technical"]), ("Color Balance RGB / published", published["warm"]),
             ("Technical WB / replay", rendered["technical"]), ("Added color edit / replay off", rendered["off"]),
             ("Added color edit / replay on", rendered["on"]))
    art = Image.new("RGB",(1200,630),"#20252b")
    draw = ImageDraw.Draw(art)
    for i,(label,pixels) in enumerate(tiles):
        x, y = i%3*400+10, i//3*315+8
        draw.text((x,y),label,fill="white")
        art.paste(ImageOps.contain(Image.fromarray(pixels),(380,280)),(x,y+18))
    art.save(path)
    return sha(path.read_bytes())


def run(source, cli, out, *, opencl=False, reverse=False):
    began = monotonic()
    if any(not item.as_posix().isascii() for item in (source,cli,out)):
        raise ValueError("Use an ASCII alias for existing darktable")
    files, published, intake = audit_sources(source)
    raw = source/"published.orf"
    data = raw.read_bytes()
    if (len(data),sha1(data).hexdigest()) != RAW or sha(cli.read_bytes()) != CLI_SHA:
        raise ValueError("Unexpected RAW or existing darktable identity")
    out.mkdir()
    write_json(out/"intake.json", dict(intake, raw_sha256=sha(data), raw_sha1=RAW[1]))
    original = files["warm.xmp"]
    off, byte = disable_added(original)
    profiles = dict(on=original, off=off, technical=files["technical.xmp"])
    rendered, exports = {}, {}
    try:
        order = tuple(reversed(profiles)) if reverse else profiles
        for name in order:
            rendered[name],exports[name] = render(raw,cli,out/name,profiles[name],began+180,
                                                  opencl=opencl, shared_cache=out/"cache" if opencl else None)
            print(name, exports[name]["pixels_sha256"], flush=True)
    except (ValueError,subprocess.SubprocessError) as error:
        write_json(out/"failure.json",dict(error=str(error),completed=sorted(exports),toggle_byte=byte))
        raise
    identity = {key: gradient_match(published[key], rendered["technical" if key=="technical" else "on"])
                for key in ("technical","warm")}
    geometry = all(values["gradient"]>=.95 for values in identity.values())
    readouts = {"published": summarize(published["technical"],published["warm"]),
                "replay_added": summarize(rendered["off"],rendered["on"]),
                "technical_to_off": summarize(rendered["technical"],rendered["off"])}
    script = Path(__file__)
    write_json(out/"results.json",dict(
        intake_sha256=sha((out/"intake.json").read_bytes()), toggle_byte=byte, opencl=opencl,
        one_byte=True, off_xmp_sha256=sha(off), on_xmp_sha256=sha(original), cli_sha256=CLI_SHA,
        source_sha256=sha(script.read_bytes()),
        protocol_sha256=sha(script.with_name("playraw-snow-authored-warmth-protocol.md").read_bytes()),
        public_replay=identity, geometry_passed=geometry, regions=BOXES, exports=exports,
        publication_color_close={key: row["mean_abs_error"] <= 3 for key,row in identity.items()},
        foreground_snow_preserved=readouts["replay_added"]["foreground_snow"]["mae"] <= 3,
        warm_regions=[key for key in ("lit_ridge","lit_rock") if readouts["replay_added"][key]["red_minus_blue"] > 0],
        readouts=readouts, one_author_switch_measurable=geometry and readouts["replay_added"]["whole"]["mae"]>=1,
        board=board(out/"comparison.png",published,rendered),
    ))
    print(f"Elapsed: {monotonic()-began:.2f} seconds")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for parameter in ("source","darktable","out"):
        parser.add_argument(parameter,type=Path)
    parser.add_argument("--opencl", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    args=parser.parse_args()
    run(args.source.absolute(),args.darktable.absolute(),args.out.absolute(), opencl=args.opencl, reverse=args.reverse)
