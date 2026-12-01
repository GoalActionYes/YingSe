"""Intake fixed UTD frame slices and make separate optical/digital weak-exposure controls."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic
from zipfile import ZipFile
import json
import subprocess

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageOps

from audit_gros_portrait_light import MIB, PublicRange
from probe_reference_relative_cast import digest, encoded, linear
from verify_clemons_frontal_warmth import WEIGHTS, project_color


BASE_URL = "https://personal.utdallas.edu/~kehtar/ImageEnhancement/HDR/Scenes/"
ARCHIVES = {
    "Scene-01": (18447997, '"1197e7d-52fed25f32680"'),
    "Scene-02": (17507299, '"10b23e3-52fed2d573d80"'),
}
FRAMES = (1, 13, 14, 15, 16, 17, 18, 34)
PAIRS = ((15,16), (16,17), (14,15), (17,18), (13,14))
TIMES = dict(zip(FRAMES, map(float, map(Fraction, ("1/2", "1/30", "1/40", "1/50", "1/60", "1/80", "1/100", "1/4000")))))
EXIF_FIELDS = {"shutter": 33434, "f_number": 33437, "iso": 34855, "white_balance": 41987}
LIMIT = 8 * MIB


def put_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def read_metadata(image):
    if image.format != "JPEG" or getattr(image, "n_frames", 1) != 1:
        raise ValueError("Expected single-frame JPEG")
    main = image.getexif()
    exif = main.get_ifd(34665)
    values = {name: float(exif[key]) if key in exif else None for name, key in EXIF_FIELDS.items()}
    profile = image.info.get("icc_profile")
    return dict(values, model=main.get(272), orientation=int(main.get(274, 1)), size=list(image.size),
                icc=sha256(profile).hexdigest() if profile else None)


def fetch_archive(out, name, settings, proxy):
    size, version = settings
    reader = PublicRange(limit=LIMIT, proxy=proxy, url=f"{BASE_URL}{name}.zip", archive_size=size, archive_tag=version)
    directory = out / name
    directory.mkdir()
    records = {}
    with ZipFile(reader) as zip_file:
        directory_items = [item for item in zip_file.infolist() if item.filename.lower().endswith(".jpg")]
        expected = {f"{name}/f ({number}).jpg" for number in range(1, 35)}
        if {item.filename for item in directory_items} != expected or len(directory_items) != len(expected):
            raise ValueError("Unexpected bracket file directory")
        for number in FRAMES:
            member = zip_file.getinfo(f"{name}/f ({number}).jpg")
            if member.file_size > MIB or member.compress_size > MIB:
                raise ValueError(f"Frame oversize: {member.filename}")
            raw = zip_file.read(member)
            with Image.open(BytesIO(raw)) as image:
                metadata = read_metadata(image)
                image.verify()
            (directory / f"{number}.jpg").write_bytes(raw)
            records[str(number)] = dict(crc32=f"{member.CRC:08x}", bytes=len(raw), sha256=sha256(raw).hexdigest(), metadata=metadata)
    return dict(length=size, etag=version, bytes_read=reader.transferred, frames=records)


def fetch(out, proxy):
    out.mkdir()
    args = ["curl.exe", "--fail", "--silent", "--show-error", "--max-time", "12", "--max-filesize", "4096"]
    if proxy:
        args.extend(("--proxy", proxy))
    info = subprocess.run([*args, f"{BASE_URL}info.txt"], capture_output=True, check=True).stdout
    schedule_text = info.decode("ascii").split("Exposure times (s):",1)[1]
    schedule = tuple(float(Fraction(value.strip())) for value in schedule_text.split(","))
    if len(schedule) != 34 or any(schedule[index-1] != expected for index, expected in TIMES.items()):
        raise ValueError("Published shutter sequence changed")
    (out / "info.txt").write_bytes(info)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {name: pool.submit(fetch_archive, out, name, settings, proxy) for name, settings in ARCHIVES.items()}
        results = {name: future.result() for name, future in futures.items()}
    put_json(out / "intake.json", dict(info_sha256=sha256(info).hexdigest(), info_bytes=len(info), scenes=results))
    print({key: value["bytes_read"] for key, value in results.items()})


def preview(path, proof):
    if digest(path) != proof["sha256"]:
        raise ValueError(f"Changed archived frame: {path}")
    with Image.open(path) as source:
        assert read_metadata(source) == proof["metadata"]
        profile = source.info.get("icc_profile")
        image = ImageOps.exif_transpose(source).convert("RGB")
        if profile:
            image = ImageCms.profileToProfile(image, BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB")
        image.thumbnail((640,640), Image.Resampling.BILINEAR)
        return np.asarray(image)


def middle(image):
    h, w = image.shape[:2]
    return image[h//10:h-h//10, w//10:w-w//10]


def geometry(first, second):
    gray = [np.asarray(Image.fromarray(f).convert("L").filter(ImageFilter.GaussianBlur(1.5)), dtype=float) for f in (first, second)]
    gradients = [np.concatenate([np.diff(g, axis=axis).ravel() for axis in (0,1)]) for g in gray]
    a, b = gradients
    power = np.linalg.norm(a) * np.linalg.norm(b)
    score = float(np.vdot(a,b) / power) if power > 0. else None
    h, w = gray[0].shape
    window = np.hanning(h)[:,None] * np.hanning(w)[None,:]
    a, b = [np.fft.rfft2((g-g.mean())*window) for g in gray]
    cross = a * np.conj(b)
    amplitude = np.abs(cross)
    normalized = np.divide(cross, amplitude, out=np.zeros_like(cross), where=amplitude > 1e-8)
    estimate = np.fft.irfft2(normalized, s=(h,w), axes=(0,1))
    side = np.unravel_index(np.argmax(estimate), estimate.shape)
    shift = [int(i if i <= size//2 else i-size) for i,size in zip(side, (h,w))]
    return dict(gradient_cosine=score, estimated_shift_yx=shift, phase_peak=float(estimate[side]))


def fit_darkening(green, desired):
    lo, hi = -.36, -.06
    for _ in range(18):
        value = (lo+hi)/2
        if np.median(encoded(green*np.exp(value))) < desired:
            lo = value
        else:
            hi = value
    return min((lo,hi), key=lambda v: (abs(float(np.median(encoded(green*np.exp(v))))-desired), abs(v)))


def compare(first, second, first_meta, second_meta, frames, ordered_source=True):
    h, l = frames
    a, b = (meta["shutter"] for meta in (first_meta, second_meta))
    complete_time = a is not None and b is not None and min(a,b) > 0
    tagged_delta = float(np.log2(a/b)) if complete_time else None
    time_error = [float(np.log2(value/TIMES[number])) if value and value > 0 else None
                  for value,number in zip((a,b), frames)]
    info = dict(members=list(frames), nominal_ev=float(np.log2(TIMES[h]/TIMES[l])), tagged_ev=tagged_delta,
                time_error_ev=time_error, time_support="exif" if complete_time else "scene_and_monotone_pixels", passed=False)
    same_capture = all(first_meta[name] == second_meta[name] for name in ("size", "orientation", "model", "iso", "f_number", "icc"))
    if first.shape != second.shape or not same_capture or any(abs(v) > .1 for v in time_error if v is not None):
        return dict(info, reason="capture_identity"), None
    if not complete_time and not ordered_source:
        return dict(info, reason="order_not_supported"), None
    first_inner, second_inner = middle(first), middle(second)
    evidence = geometry(first_inner, second_inner)
    valid = np.logical_and.reduce([((pixels >= 16) & (pixels <= 239)).all(axis=2) for pixels in (first_inner, second_inner)])
    luma_difference = first_inner.astype(np.int32) - second_inner
    shown_drop = float((luma_difference @ WEIGHTS).mean()/10000)
    info.update(evidence, central_coverage=float(valid.mean()), mean_ydrop=shown_drop)
    if (evidence["gradient_cosine"] is None or evidence["gradient_cosine"] < .90 or max(map(abs,evidence["estimated_shift_yx"])) > 1
            or info["central_coverage"] < .5 or shown_drop < 3.):
        return dict(info, reason="central_geometry_or_signal"), None
    expected_median = float(np.median(second_inner[...,1][valid]))
    unmodified = float(np.median(first_inner[...,1][valid]))
    gain = fit_darkening(linear(first_inner[...,1][valid]), expected_median)
    matched = encoded(linear(first)*np.exp(gain))
    profile = middle(matched)[valid]
    adjusted_median = float(np.median(profile[:,1]))
    error = np.subtract(profile, second_inner[valid], dtype=np.int32)
    proof = dict(gain_log=gain, green_medians=[unmodified,expected_median,adjusted_median],
                 abs_mae=float(np.abs(error).mean()), luma_mae=float(np.abs(error @ WEIGHTS).mean()/10000),
                 chroma_mae=float(np.abs(project_color(error)).mean()))
    passed = abs(adjusted_median - expected_median) <= 1.
    return dict(info, proof=proof, passed=passed, reason="matched" if passed else "target_median_outside_range"), matched


def save_bytes(path, array):
    Image.fromarray(array).save(path)
    return digest(path)


def comparison_card(directory, light, optical, digital, has_exif):
    w, h = Image.fromarray(light).size
    card = Image.new("RGB", (w*3, h+30), (22,22,22))
    draw = ImageDraw.Draw(card)
    labels = ("Camera base", "Shorter shutter" if has_exif else "Darker frame from capture stack",
              "Base image digitally darkened")
    values = (light, optical, digital)
    for index,(name,photo) in enumerate(zip(labels,values)):
        draw.text((w*index+8,8), name, fill="white")
        card.paste(Image.fromarray(photo), (w*index,30))
    card.save(directory / "comparison.png")


def check_from_archive(source, destination):
    start = monotonic()
    intake = json.loads((source / "intake.json").read_bytes())
    assert digest(source / "info.txt") == intake["info_sha256"]
    receipts = intake["scenes"]
    destination.mkdir()
    report = {}
    for name, record in receipts.items():
        folder = destination / name
        folder.mkdir()
        frames = record["frames"]
        pictures = {number: preview(source / name / f"{number}.jpg", frames[str(number)]) for number in FRAMES}
        ordered = [float(np.median(middle(pictures[number])[...,1])) for number in FRAMES]
        monotone = all(a > b for a,b in zip(ordered, ordered[1:]))
        all_tests, exports = [], {}
        for first, second in PAIRS:
            a,b = pictures[first], pictures[second]
            outcome, image = compare(a,b,frames[str(first)]["metadata"],frames[str(second)]["metadata"],(first,second),monotone)
            all_tests.append(outcome)
            if outcome["passed"] and not exports:
                exports = {label: save_bytes(folder / f"{label}.png", frame)
                           for label,frame in (("base",a),("optical",b),("digital",image))}
                comparison_card(folder,a,b,image,outcome["time_support"] == "exif")
                exports["comparison"] = digest(folder / "comparison.png")
        report[name] = dict(frame_order=FRAMES, medians=ordered, monotone=monotone,
                            metadata_rows=frames, comparisons=all_tests, exports=exports)
    if monotonic() - start > 90:
        raise TimeoutError("Local bracket comparison exceeded CPU budget")
    put_json(destination / "results.json", report)
    print({name:[v["members"] for v in row["comparisons"] if v["passed"]] for name,row in report.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="mode", required=True)
    downloader = subs.add_parser("fetch")
    downloader.add_argument("out", type=Path)
    downloader.add_argument("--proxy")
    check = subs.add_parser("compare")
    check.add_argument("source", type=Path)
    check.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.mode == "fetch":
        fetch(args.out,args.proxy)
    else:
        check_from_archive(args.source,args.destination)
