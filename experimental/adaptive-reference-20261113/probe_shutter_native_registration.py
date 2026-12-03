"""Isolate the effect of native PDF sampling on the Lightroom screenshot fit."""

from argparse import ArgumentParser
from pathlib import Path


PDF_SHA = "0c9431f7f229b88a12c9affde56044919c6831903064be775973eafc98807d12"
ICC_SHA = "2b3aa1645779a9e634744faf9b01e9102b0c9b88fd6deced7934df86b949af7e"
STREAMS = (
    ("/Im2", 854, "62482e4506407e54455f190b1f762af59f10c69b1bc5668a09c0421fa43ee468"),
    ("/Im3", 855, "20daede9be3b6e2145200716b606ad161a42f32ba24f5706c11bc9cc4fb5ad80"),
)
POSES = ("wall", "shirt")
PROTOCOL = Path(__file__).with_name("shutter-native-registration-protocol.md")
SIZE = (840, 503)
PDF_IMAGE = (67.6799927, 271.340059, 403.199967, 241.19998)
PAGE_SCALE = 200 / 72


def extract(pdf, output):
    from hashlib import sha256
    from pypdf import PdfReader

    if sha256(pdf.read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError("Unexpected publication PDF")
    output.mkdir()
    page = PdfReader(pdf).pages[159]
    for name, (key, object_id, checksum) in zip(("before", "after"), STREAMS, strict=True):
        obj = page["/Resources"]["/XObject"].raw_get(key)
        image = obj.get_object()
        if obj.idnum != object_id or image["/Filter"] != "/JPXDecode" or (
                image["/Width"], image["/Height"]) != SIZE:
            raise ValueError(f"Unexpected PDF image object: {key}")
        space, icc = image["/ColorSpace"]
        if space != "/ICCBased" or sha256(icc.get_object().get_data()).hexdigest() != ICC_SHA:
            raise ValueError(f"Changed PDF sRGB profile: {key}")
        pixels = image.get_data()
        if sha256(pixels).hexdigest() != checksum:
            raise ValueError(f"Changed JPEG 2000 stream: {key}")
        (output / f"{name}.jp2").write_bytes(pixels)


def verify_and_run(sheet, parent, out, reverse):
    import cv2
    import numpy as np
    from PIL import Image

    from probe_aligned_cubic_pilot import cubic_mapping, learn
    from probe_lutbench_shared_look_coverage import measure
    from probe_portrait_published_edits import diagnose_alignment
    from probe_shared_look_rgb_bound import direct_controls, encode, jointly_optimal, mae, median_intervals
    from probe_shutter_lucas_shared_grade import AREAS, CROPS
    from probe_signature_portrait_opposed_grades import passed_image
    from probe_target_mirror_chroma import checked_json, digest, json_to, panel, save
    from reference_color_app.lut import apply_mapping
    from spatial_render import finish_spatial

    cv2.setNumThreads(2)
    direct_controls()
    parent_results = checked_json(parent / "results.json",
                                  "32aa07dd77f1917308f691245d0d279aa235caa5e71c0ae504d5e8e88ec66586")
    co = [sheet / f"{label}.jp2" for label in ("before", "after")]
    images = []
    for path, (_, _, checksum) in zip(co, STREAMS, strict=True):
        if digest(path) != checksum:
            raise ValueError("Changed native source")
        with Image.open(path) as frame:
            if frame.format != "JPEG2000" or frame.size != SIZE or frame.mode != "RGB":
                raise ValueError("Unexpected decoded image")
            images.append(frame.copy())
    out.mkdir()
    retained = slice(2, -2)
    cases, stills, boards = {}, {}, {}

    def native_xy(x, y):
        left, bottom, width, height = PDF_IMAGE
        return (round((x / PAGE_SCALE - left) / width * SIZE[0]),
                round((y / PAGE_SCALE - (720 - bottom - height)) / height * SIZE[1]))

    def move(image, dx, dy):
        affine = np.array([[1, 0, dx], [0, 1, dy]], dtype=np.float32)
        return cv2.warpAffine(image, affine, image.shape[1::-1], flags=cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REFLECT_101)[retained, retained]

    def evaluate(before, after):
        y, x = np.indices(before.shape[:2])
        first = ((x // 16 + y // 16) % 2 == 0)
        folds, preview, first_map = [], None, None
        for i, train in enumerate((first, ~first)):
            coefficients = learn(before, after, train.ravel())
            if coefficients is None:
                raise RuntimeError("Unstable fixed cubic fit")
            mapping = cubic_mapping(coefficients)
            guess = apply_mapping(before, mapping, 1)
            held = np.abs(np.subtract(guess[~train], after[~train], dtype=np.int16))
            folds.append({"pixels": int((~train).sum()), "mae": float(held.mean()),
                          "p95": float(np.quantile(held, .95))})
            if i == 0:
                preview, first_map = guess, mapping
        return folds, preview, first_map

    for name in reversed(POSES) if reverse else POSES:
        record = parent_results["alignment"][name]["files"]
        stored = []
        for label in ("before", "after"):
            path = parent / "inputs" / f"{name}-{label}.png"
            if digest(path) != record[label]["sha256"]:
                raise ValueError(f"Changed previous rendition: {name}/{label}")
            with Image.open(path) as frame:
                stored.append(np.asarray(frame))

        (x, y), _, (w, h) = CROPS[name]
        left, upper = native_xy(x, y)
        right, lower = native_xy(x + w, y + h)
        original, edited = (np.asarray(img.crop((left, upper, right, lower))) for img in images)
        registration = diagnose_alignment(original, edited)
        zero_before = diagnose_alignment(original, original)["shift"]
        zero_after = diagnose_alignment(edited, edited)["shift"]
        if max(abs(a - b) for a, b in zip(zero_before, zero_after, strict=True)) >= .05:
            raise RuntimeError("Zero-displacement controls disagree")
        # Phase correlation can add 0.5 to an odd padded dimension, even for identical frames.
        dx, dy = (value - zero for value, zero in zip(registration["shift"], zero_before, strict=True))
        registration["zero_control_shift"] = zero_before
        registration["zero_corrected_shift"] = [dx, dy]
        admitted = registration["same_coordinates"] and max(abs(dx), abs(dy)) <= 1
        cases[name] = {"native_crop": (left, upper, right, lower), "registration": registration,
                       "admitted": admitted, "fits": {}}
        stages = {"publication_page": stored, "native": (original[retained, retained], edited[retained, retained])}
        if admitted:
            stages["equal_smoothing"] = (move(original, dx / 2, dy / 2), move(edited, dx / 2, dy / 2))
            stages["midpoint_aligned"] = (stages["equal_smoothing"][0], move(edited, -dx / 2, -dy / 2))
        row = {}
        for label, (before, after) in stages.items():
            folds, prediction, mapping = evaluate(before, after)
            cases[name]["fits"][label] = {"folds": folds, "png": save(out / f"{name}-{label}-reconstruction.png",
                                                                      prediction)}
            row[label] = prediction
        if admitted:
            before, after = stages["midpoint_aligned"]
            row["author-aligned"] = after
            zones = {"whole": np.ones(before.shape[:2], bool)}
            for zone, (x1, y1, x2, y2) in AREAS[name].items():
                a, b = native_xy(x1, y1)
                c, d = native_xy(x2, y2)
                area = np.zeros(before.shape[:2], bool)
                area[b-upper-2:d-upper-2, a-left-2:c-left-2] = True
                zones[zone] = area
            truth = finish_spatial(before, after, .8)
            stills[name] = (before, truth, zones, mapping)
            cases[name]["aligned_registration"] = diagnose_alignment(before, after)
            fits = cases[name]["fits"]
            delta = [a["mae"] - b["mae"] for a, b in zip(fits["equal_smoothing"]["folds"],
                                                       fits["midpoint_aligned"]["folds"], strict=True)]
            cases[name]["alignment_qualifies"] = min(delta) >= .5 and max(
                item["mae"] for item in fits["midpoint_aligned"]["folds"]) <= 3
            cases[name]["alignment_improvement"] = delta
            save(out / f"{name}-source-aligned.png", before)
            save(out / f"{name}-author-aligned.png", after)
        boards[name] = row

    def scores(result, name):
        before, truth, zones, _ = stills[name]
        return {zone: measure(result, before, truth, area) for zone, area in zones.items()}

    if len(stills) == len(POSES):
        (a, answer_a, _, _), (b, answer_b, _, _) = (stills[p] for p in POSES)
        joint = jointly_optimal(encode(a), answer_a, encode(b), answer_b)
        for name, result, donor in zip(POSES, joint, reversed(POSES), strict=True):
            before, truth, _, _ = stills[name]
            codes = encode(before)
            keys, median, _ = median_intervals(codes, truth)
            best = median[np.searchsorted(keys, codes)].reshape(before.shape)
            shared = result.reshape(before.shape)
            data = cases[name]
            data["lower_bound_80"] = {"single_rgb": scores(best, name), "shared_rgb": scores(shared, name),
                                      "whole_scene_single": mae(best, truth), "whole_scene_shared": mae(shared, truth)}
            save(out / f"{name}-single-exact.png", best)
            save(out / f"{name}-shared-exact.png", shared)
            if cases[donor]["alignment_qualifies"]:
                fitted = finish_spatial(before, apply_mapping(before, stills[donor][3], 1), .8)
                observed = scores(fitted, name)
                data["cross_scene_cubic"] = {"scores": observed, "passed": passed_image(observed),
                                             "sha256": save(out / f"{name}-transfer.png", fitted)}
    board = panel(out / "comparison.png", {name: boards[name] for name in POSES})
    json_to(out / "results.json", {"publication_pdf": PDF_SHA, "publication_icc": ICC_SHA,
                                   "protocol": digest(PROTOCOL), "board": board,
                                   "cases": {name: cases[name] for name in POSES}})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    read = actions.add_parser("extract")
    read.add_argument("pdf", type=Path)
    read.add_argument("out", type=Path)
    evaluate = actions.add_parser("check")
    evaluate.add_argument("sheets", type=Path)
    evaluate.add_argument("parent", type=Path)
    evaluate.add_argument("out", type=Path)
    evaluate.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.action == "extract":
        extract(args.pdf, args.out)
    else:
        verify_and_run(args.sheets, args.parent, args.out, args.reverse)