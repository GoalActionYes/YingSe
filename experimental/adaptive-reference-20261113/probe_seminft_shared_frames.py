"""Check shared geometrical support on the published Synthetic50 triplets."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import monotonic
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image, ImageOps
import torch

from background_intervention import target_regions
from probe_aligned_cubic_pilot import cubic_mapping, learn
from probe_gros_local_editor_channel import serving
from probe_target_mirror_chroma import checked_json, checked_rgb, digest, panel, save
from probe_warmth_development_workbench import (
    CHECKPOINT, Case, Picture, export_cases, read_export, record_routes, research13, stable,
)
from reference_color_app.lut import apply_mapping
from spatial_render import finish_spatial


ARCHIVE_SHA = "cba93dba174c24344dfdcd907b7278674a38acf190292e94e2d4568a715a5956"
PROTOCOL = Path(__file__).with_name("seminft-shared-frames-protocol.md")
ROOM_REGIONS = Path(__file__).with_name("mit-raw-crossed-opposed-regions.json")
REGION_SHA = "1d4cf4f718f20e589d33b7e27511289a1ed5062582487da9a42fedbfedb55d3a"
NEGATIVES = {
    "copyroom-0": "a1db4dd447f307ef55fb7a15e2bd781ebccdca9bb5352628536bd9886bb21f65",
    "copyroom-4": "95e92b89a63837872b3bdfd3f2fc7427403a5eee3c1faab96d80c1a8c35e6edb",
    "living-0": "7d205b00b471a69e3b8ef35cbaf6270d3bcd92dec6051944fa8ac48a52b90f83",
    "living-4": "adeeb5394d72364867d75c5c07b97282804414a9cc21155e8103bb8d287f5a43",
}
STRENGTH = .8
BLOCK = 32


def read_image(archive, identifier, role):
    record = archive.getinfo(f"Synthetic50/{identifier}_{role}.jpg")
    if not 0 < record.file_size <= 512_000:
        raise ValueError("Unexpected JPEG size")
    raw = archive.read(record)
    with Image.open(BytesIO(raw)) as source:
        if source.format != "JPEG" or source.mode != "RGB" or source.size != (512, 512):
            raise ValueError("Unexpected Synthetic50 format")
        return np.asarray(ImageOps.exif_transpose(source)), sha256(raw).hexdigest()


def thumbnail(rgb, size):
    return cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)


def gradients(gray):
    image = gray.astype(np.float64)
    return np.r_[np.diff(image, axis=0).ravel(), np.diff(image, axis=1).ravel()]


def correlation(first, second):
    a, b = gradients(first), gradients(second)
    a -= a.mean()
    b -= b.mean()
    divisor = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / divisor) if divisor else 0.


def ratio_pairs(matcher, source, reference):
    return {near.queryIdx: near.trainIdx for near, far in matcher.knnMatch(source, reference, k=2)
            if near.distance < .72 * far.distance}


def geometric_align(target, reference, detector):
    h, w = target.shape[:2]
    rh, rw = reference.shape[:2]
    if abs((w / h) / (rw / rh) - 1) > .02:
        return None, {"reason": "different aspect"}
    factor = min(1., 512 / max(h, w))
    width, height = round(w * factor), round(h * factor)
    source, guide = [thumbnail(view, (width, height)) for view in (target, reference)]
    gray = [cv2.cvtColor(view, cv2.COLOR_RGB2GRAY) for view in (source, guide)]
    (first, f), (second, s) = [detector.detectAndCompute(view, None) for view in gray]
    if f is None or s is None or min(len(f), len(s)) < 2:
        return None, {"reason": "insufficient descriptors"}
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    fw, bw = ratio_pairs(matcher, f, s), ratio_pairs(matcher, s, f)
    mutual = sorted((i, j) for i, j in fw.items() if bw.get(j) == i)
    if len(mutual) < 16:
        return None, {"reason": "too few mutual matches", "matches": len(mutual)}
    dst, src = [np.array(points, np.float32) for points in zip(*[(first[i].pt, second[j].pt) for i, j in mutual])]
    cv2.setRNGSeed(1768)
    transform, inliers = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC,
                                                    ransacReprojThreshold=2, maxIters=2000,
                                                    confidence=.99, refineIters=10)
    if transform is None or inliers is None:
        return None, {"reason": "no geometric fit", "matches": len(mutual)}
    matched = dst[inliers.reshape(-1).astype(bool)]
    spread = np.ptp(matched, axis=0) / [width, height] if len(matched) else np.zeros(2)
    scale = float(np.hypot(transform[0, 0], transform[1, 0]))
    angle = float(np.degrees(np.arctan2(transform[1, 0], transform[0, 0])))
    detail = dict(matches=len(mutual), inliers=len(matched), spread=spread.tolist(), scale=scale, angle=angle,
                  translation=transform[:, 2].tolist())
    if (len(matched) < max(16, len(mutual) / 2) or float(spread.min()) < .20 or not .8 <= scale <= 1.25
            or abs(angle) > 12 or float(np.abs(transform[:, 2]).max()) > min(width, height) / 4):
        return None, dict(detail, reason="insufficient geometric evidence")
    registered = cv2.warpAffine(guide, transform, (width, height), flags=cv2.INTER_LINEAR)
    support = cv2.warpAffine(np.ones((height,width), np.float32), transform, (width,height), flags=cv2.INTER_LINEAR)
    return (source, registered, support >= .999), detail


def overlap_blocks(source, guide, support):
    h, w = support.shape
    a, b = [cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) for image in (source, guide)]
    train, test = np.zeros((2, h, w), dtype=bool)
    blocks = []
    for y in range(0, h - BLOCK + 1, BLOCK):
        for x in range(0, w - BLOCK + 1, BLOCK):
            tile = np.s_[y:y+BLOCK, x:x+BLOCK]
            if not support[tile].all():
                continue
            first, second = a[tile], b[tile]
            if min(np.sqrt(np.mean(gradients(view)**2)) for view in (first, second)) < 1:
                continue
            if correlation(first, second) < .90:
                continue
            mask = train if (x//BLOCK + y//BLOCK) % 2 == 0 else test
            mask[tile] = True
            blocks.append(tile)
    return train, test, blocks


def propose(target, reference, detector):
    aligned, detail = geometric_align(target, reference, detector)
    if aligned is None:
        return None, detail
    return fit_registered(target, aligned, detail)


def fit_registered(target, aligned, detail):
    a, b, overlap = aligned
    train, test, blocks = overlap_blocks(a, b, overlap)
    ntrain, ntest = int(train.sum()), int(test.sum())
    detail = dict(detail, train_blocks=ntrain // BLOCK**2, test_blocks=ntest // BLOCK**2,
                  overlap_fraction=(ntrain + ntest) / train.size)
    if min(ntrain, ntest) < 4 * BLOCK**2 or detail["overlap_fraction"] < .05:
        return None, dict(detail, reason="insufficient matching blocks")
    weights = learn(a, b, train.ravel())
    if weights is None:
        return None, dict(detail, reason="unsupported color fit")
    mapping = cubic_mapping(weights)
    error = np.abs(apply_mapping(a, mapping, 1).astype(np.int16) - b)
    mae, p95 = float(error[test].mean()), float(np.quantile(error[test], .95))
    worst = max(float(error[tile].mean()) for tile in blocks)
    detail = dict(detail, holdout_mae=mae, holdout_p95=p95, worst_block=worst)
    if mae > 1.5 or p95 > 4 or worst > 6:
        return None, dict(detail, reason="color holdout rejected")
    output = finish_spatial(target, apply_mapping(target, mapping, 1), STRENGTH)
    return output, dict(detail, reason="registered cubic")


def control(detector):
    rng = np.random.default_rng(2217)
    a = np.full((512, 512, 3), 55, np.uint8)
    for x, y, r in zip(rng.integers(35, 477, 95), rng.integers(35, 477, 95), rng.integers(10, 29, 95)):
        color = tuple(int(v) for v in rng.integers(35, 230, 3))
        cv2.circle(a, (int(x), int(y)), int(r), color, thickness=-1)
    a = cv2.GaussianBlur(a, (9, 9), 2)
    known = np.rint(.86 * a + [12, 18, 20]).astype(np.uint8)
    warped = cv2.warpAffine(known, np.array([[1., 0., 12.], [0., 1., -8.]]), (512, 512))
    partial = warped.copy()
    partial[164:228, 100:164] = [220, 45, 65]
    rejected, partial_detail = propose(a, partial, detector)
    if rejected is not None or partial_detail["reason"] != "color holdout rejected":
        raise ValueError("Partially edited validation block did not trigger the color holdout")
    warped[152:216, 108:172] = [220, 45, 65]
    rendered, detail = propose(a, warped, detector)
    if rendered is None:
        raise ValueError(f"Registration control not accepted: {detail}")
    mae = float(np.abs(rendered.astype(np.int16) - finish_spatial(a, known, STRENGTH)).mean())
    if mae > 1.5:
        raise ValueError("Registered positive failed to recover expected grade")
    return dict(detail, decoded_mae=mae, partial_block_rejection=partial_detail)


def prepare(archive, out, base, reverse):
    identifiers = [f"{idx:04}" for idx in range(1, 51)]
    images, inputs = {}, {}
    for identifier in sorted(identifiers, reverse=reverse):
        name = f"synthetic/{identifier}"
        folder = out / "inputs" / name
        folder.mkdir(parents=True)
        photos, hashes = {}, {}
        for role in ("source", "ref"):
            rgb, hashes[role] = read_image(archive, identifier, role)
            path = folder / f"{role}.png"
            photos[role] = Picture(path, save(path, rgb))
        images[name] = Case(photos["source"], {"ref": photos["ref"]}, {})
        inputs[name] = hashes
    rooms = base / "mit-raw-crossed-opposed-prepared-a"
    for name, stamp in NEGATIVES.items():
        if digest(rooms / f"{name}-off.png") != stamp:
            raise ValueError(f"Changed physical control: {name}")
    for name, stamp in sorted(NEGATIVES.items(), reverse=reverse):
        other = name[:-1] + ("4" if name.endswith("0") else "0")
        images[f"lights/{name}"] = Case(Picture(rooms / f"{name}-off.png", stamp),
                                       {"ref": Picture(rooms / f"{other}-off.png", NEGATIVES[other])}, {})
    return images, inputs


def proposal_exports(out, cases, old, detector):
    proposals = {}
    for name, case in cases.items():
        target = checked_rgb(case.target.path, case.target.sha256)
        donor = case.references["ref"]
        source = checked_rgb(donor.path, donor.sha256)
        receipt = old["outputs"][name]["ref"]
        baseline = read_export(out / "13" / "cases" / name / "ref.png", receipt["output"], target.shape)
        if np.array_equal(target, source) or receipt["analysis"]["method"] == "aligned":
            pixels, metadata = None, {"reason": "existing aligned or identical"}
        else:
            pixels, metadata = propose(target, source, detector)
        folder = out / "new" / name
        folder.mkdir(parents=True)
        applied = pixels is not None
        checksum = save(folder / "ref.png", pixels if applied else baseline)
        proposals[name] = dict(output=checksum, applied=applied, readout=metadata)
    return proposals


def quality(archive, out, cases, sources, exports, proposals, baseline_root=None):
    baseline_root = out if baseline_root is None else baseline_root
    face_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    storage = cv2.FileStorage(face_path.read_text(encoding="utf-8"), cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
    faces = cv2.CascadeClassifier()
    if not storage.isOpened() or not faces.read(storage.getFirstTopLevelNode()) or faces.empty():
        raise ValueError("Missing existing offline face detector")
    storage.release()
    walls = checked_json(ROOM_REGIONS, REGION_SHA)
    results = {}
    for name, case in sorted(cases.items()):
        suite, identifier = name.split("/")
        original = checked_rgb(case.target.path, case.target.sha256)
        gray = cv2.cvtColor(original, cv2.COLOR_RGB2GRAY)
        metrics = target_regions(original, np.zeros(gray.shape, bool))
        masks = {area: metrics[area] for area in ("whole", "neutral_proxy")}
        sample = {"prediction": proposals[name], "inputs": sources.get(name)}
        if suite == "synthetic":
            reference, sample["target_sha256"] = read_image(archive, identifier, "target")
            agreement = correlation(gray, cv2.cvtColor(reference, cv2.COLOR_RGB2GRAY))
            detected = faces.detectMultiScale(gray, 1.1, 5, minSize=(42, 42))
            for index, (x, y, w, h) in enumerate(sorted(map(tuple, detected))):
                mask = np.zeros(gray.shape, bool)
                mask[y+int(h*.55):y+int(h*.75), x+int(w*.22):x+int(w*.78)] = True
                masks[f"face_{index+1}"] = mask
            sample["ground_truth_spatial_agreement"] = agreement
            sample["eligible"] = agreement >= .75
            expected = finish_spatial(original, reference, STRENGTH)
        else:
            sample["eligible"] = True
            for label, boxes in walls[identifier.split("-")[0]].items():
                mask = np.zeros(gray.shape, bool)
                for x1, y1, x2, y2 in boxes:
                    mask[y1:y2, x1:x2] = True
                masks[label] = mask
            expected = original
        frames = {arm: read_export(baseline_root / arm / "cases" / name / "ref.png", rows["outputs"][name]["ref"]["output"],
                                   original.shape) for arm, rows in exports.items()}
        frames["new"] = read_export(out / "new" / name / "ref.png", proposals[name]["output"], original.shape)
        frames["13-half"] = finish_spatial(original, frames["13"], .5)
        sample["readings"] = {}
        for arm, view in {"original": original, **frames}.items():
            regions = {}
            for label, mask in masks.items():
                if int(mask.sum()) < 128:
                    regions[label] = None
                    continue
                a, b, d = [pixels[mask].astype(np.float64) for pixels in (original, expected, view)]
                error = float(np.abs(d - b).mean())
                change = b - a
                power = float(np.square(change).sum())
                projection = float(np.sum((d - a) * change) / power) if power else None
                required = float(np.abs(change).mean()) > 1
                regions[label] = dict(error=error, projection=projection, pixels=len(a),
                                      passed=error <= 3 and (not required or .75 <= projection <= 1.25))
            eligible = sample["eligible"] and all(r["passed"] for r in regions.values() if r is not None)
            sample["readings"][arm] = dict(passed=eligible, regions=regions)
        sample["worst_regression"] = max(
            region["error"] - sample["readings"]["13"]["regions"][key]["error"]
            for key, region in sample["readings"]["new"]["regions"].items() if region is not None)
        donor = case.references["ref"]
        reference = checked_rgb(donor.path, donor.sha256)
        images = {"input": {"target": original, "reference": reference, "expected": expected}, "workbench": frames}
        sample["board"] = panel(out / "new" / name / "compare.png", images)
        results[name] = sample
    return results, digest(face_path)


def finish(archive, out, cases, inputs, exports, detector, positive):
    clock = monotonic()
    proposals = proposal_exports(out, cases, exports["13"], detector)
    for arm, rows in exports.items():
        for name, case in cases.items():
            original = checked_rgb(case.target.path, case.target.sha256)
            target_id = rows["targets"][name]
            png = out / arm / f"identity-{target_id}.png"
            np.testing.assert_array_equal(read_export(png, rows["identities"][target_id], original.shape), original)
    results, face_hash = quality(archive, out, cases, inputs, exports, proposals)
    if monotonic() - clock > 300:
        raise TimeoutError("Candidate evaluation exceeded frozen budget")
    positives = {k: v for k, v in results.items() if k.startswith("synthetic/")}
    improved = [name for name, row in positives.items() if row["readings"]["new"]["passed"] and not row["readings"]["13"]["passed"]]
    lost = [name for name, row in positives.items() if row["readings"]["13"]["passed"] and not row["readings"]["new"]["passed"]]
    negative = [name for name, row in results.items() if name.startswith("lights/") and row["prediction"]["applied"]]
    worst = [name for name, row in results.items() if row["worst_regression"] > 2]
    counts = {arm: sum(r["readings"][arm]["passed"] for r in positives.values()) for arm in positives["synthetic/0001"]["readings"]}
    brief = dict(passed=counts, new_joint=improved, lost_joint=lost, triggered_capture=negative,
                 severe_regression=worst, eligible=sum(row["eligible"] for row in positives.values()),
                 new_route=sum(row["prediction"]["applied"] for row in positives.values()))
    report = dict(archive_sha256=ARCHIVE_SHA, script_sha256=digest(Path(__file__)), model=CHECKPOINT,
                  protocol_sha256=sha256(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                  face_detector_sha256=face_hash, synthetic_control=positive, summary=brief,
                  cases=results, exports=exports)
    (out / "results.json").write_bytes((json.dumps(report, indent=2, sort_keys=True, allow_nan=False)+"\n").encode())
    print(brief, flush=True)


def run(base, source, out, reverse):
    if source.stat().st_size != 5982169 or digest(source) != ARCHIVE_SHA:
        raise ValueError("Changed public archive")
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    detector = cv2.SIFT_create(nfeatures=1000, contrastThreshold=.022)
    positive = control(detector)
    out.mkdir()
    with ZipFile(source) as archive:
        cases, inputs = prepare(archive, out, base, reverse)
        exports = {}
        for arm, factory in (("1.3", stable), ("13", research13)):
            with serving(factory(out / f"store-{arm}")) as server:
                exports[arm] = export_cases(server, out / arm, cases)
                record_routes(server.store.root, exports[arm])
        finish(archive, out, cases, inputs, exports, detector, positive)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
