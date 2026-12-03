"""Check embedded C2PA parent evidence and run a fixture-only grading comparison."""
from argparse import ArgumentParser
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path

import c2pa
import numpy as np
from PIL import Image, ImageCms, ImageOps


FIXTURES = {
    "adobe-20220124-A.jpg": (61720, "be277a89ae0a3d12334e6bec6cc9722691a37ba5"),
    "adobe-20220124-CA.jpg": (178709, "c0fc9ac13155427f8111e7b1d24bdbcebf59a8a3"),
    "adobe-20220124-C.jpg": (140297, "4b8df5e273c9694f4f9287e2064b66c2d3d33574"),
    "adobe-20220124-CI.jpg": (502356, "83d9340721bba06beb2d210a33d707574abb3ca7"),
    "adobe-20220124-E-sig-CA.jpg": (178709, "142f6dc7ba854af189b84ee58859de732aa3efef"),
    "adobe-20220124-E-dat-CA.jpg": (178709, "6284416b5a226538817f10996245b78f6eaa2b5c"),
    "adobe-20220124-E-uri-CA.jpg": (178709, "8f57168cc9e41b348f01fb24425ab9c9e6c1da42"),
}
PREFIX = "adobe-20220124-"
COLOR_ACTIONS = {"c2pa.adjustedColor", "c2pa.color_adjustments"}
MANIFEST_SHA = "833a0aa036e73d5979e53005ac7f273fc8520fd8bf1475a55b93a3300f232541"
TARGET_RESULTS = "aabfdaa2da58d78c1d8c3d748c08d9118b372873480f4dd619863ae8cfb3eea9"
ROOT = Path(__file__).resolve().parent


def digest(payload):
    return sha256(payload).hexdigest()


def read_frozen(path, checksum):
    payload = path.read_bytes()
    if digest(payload) != checksum:
        raise ValueError(f"Frozen input changed: {path}")
    return payload


def context(trust=True):
    return c2pa.Context.from_dict({
        "core": {"allowed_network_hosts": []},
        "verify": {"remote_manifest_fetch": False, "ocsp_fetch": False, "verify_trust": trust},
    })


def color_parent(active):
    assertions = [a["data"].get("actions", []) for a in active.get("assertions", [])
                  if a["label"] in {"c2pa.actions", "c2pa.actions.v2"}]
    if len(assertions) != 1 or not assertions[0]:
        return [], None
    events = assertions[0]
    names = [event["action"] for event in events]
    ingredients = active.get("ingredients", [])
    if len(ingredients) != 1 or ingredients[0].get("relationship") != "parentOf":
        return names, None
    parent = ingredients[0]
    parameters = events[0].get("parameters", {})
    references = parameters.get("ingredients", [])
    if "ingredient" in parameters:
        references = [parameters["ingredient"], *references]
    links = [row.get("url", "").rsplit("/", 1)[-1] for row in references]
    if names[0] != "c2pa.opened" or len(names) < 2 or set(names[1:]) - COLOR_ACTIONS:
        return names, None
    if len(links) != 1 or links[0] != parent.get("label"):
        return names, None
    thumbnail = parent.get("thumbnail", {})
    return names, thumbnail.get("identifier")


def evidence(payload, ctx, fixture=False):
    try:
        with BytesIO(payload) as source, c2pa.Reader("image/jpeg", source, context=ctx) as reader:
            manifest = json.loads(reader.json())
            active = manifest["manifests"][manifest["active_manifest"]]
            validation = manifest.get("validation_results", {}).get("activeManifest", {})
            failures = sorted({row["code"] for row in validation.get("failure", [])})
            successes = {row["code"] for row in validation.get("success", [])}
            names, parent = color_parent(active)
            row = {"embedded": reader.is_embedded(), "state": manifest["validation_state"],
                   "failures": failures, "actions": names, "accepted": False}
            expected = {"claimSignature.validated", "assertion.dataHash.match"}
            if not fixture:
                expected.add("signingCredential.trusted")
            if not row["embedded"] or row["state"] not in {"Valid", "Trusted"} or failures or not expected <= successes:
                return {**row, "reason": "integrity_or_trust"}, None
            if parent is None:
                return {**row, "reason": "no_matching_parent_and_color_edit"}, None
            with BytesIO() as thumbnail:
                reader.resource_to_stream(parent, thumbnail)
                data = thumbnail.getvalue()
            return {**row, "accepted": True, "preview_sha256": digest(data), "preview_bytes": len(data)}, data
    except c2pa.C2paError.ManifestNotFound:
        return {"embedded": False, "accepted": False, "reason": "manifest_not_found"}, None
    except c2pa.C2paError as error:
        return {"accepted": False, "reason": type(error).__name__.removeprefix("_C2pa")}, None


def decode(payload, size=None):
    with Image.open(BytesIO(payload)) as image:
        icc = image.info.get("icc_profile")
        oriented = ImageOps.exif_transpose(image).convert("RGB")
        if icc:
            oriented = ImageCms.profileToProfile(oriented, ImageCms.ImageCmsProfile(BytesIO(icc)),
                                                 ImageCms.createProfile("sRGB"), outputMode="RGB")
        if size and oriented.size != size:
            oriented = oriented.resize(size, Image.Resampling.LANCZOS)
        return np.asarray(oriented)


def comparison(earlier, current, preview):
    thumbnail = decode(preview)
    size = thumbnail.shape[1], thumbnail.shape[0]
    original, latest = decode(earlier), decode(current)
    ratio = size[0] / size[1]
    difference = max(abs(frame.shape[1] / frame.shape[0] / ratio - 1) for frame in (original, latest))
    before, after = decode(earlier, size), decode(current, size)
    mae = [float(np.abs(thumbnail.astype(np.int16) - frame).mean()) for frame in (before, after)]
    accepted = min(size) >= 128 and difference <= .01 and mae[0] <= 3 and mae[1] - mae[0] >= 1
    row = {"size": size, "aspect_ratio_discrepancy": difference, "rgb8_mae_to_earlier": mae[0],
           "rgb8_mae_to_current": mae[1], "matched": accepted}
    return row, (thumbnail, before, after)


def grade_fixture(base, out, arrays):
    from probe_commons_authored_portrait_replay import admit, replay
    from probe_target_mirror_chroma import checked_json, checked_rgb, panel, save

    thumbnail, before, after = arrays
    geometry = {name: admit(frame, after) for name, frame in (("parent", thumbnail), ("earlier", before))}
    if not all(result[1] for result in geometry.values()):
        return {"passed": False, "geometry": geometry}
    archive = base / "repid-held-targets-a"
    frozen = checked_json(archive / "results.json", TARGET_RESULTS)
    scores, boards, files = {}, {}, {}
    for key in ("4383", "4639"):
        source = archive / f"1831-to-{key}"
        old = frozen["pairs"][source.name]
        target = checked_rgb(source / "original.png", old["files"]["original"])
        frames = {"original": target}
        fits = {}
        for arm, frame in (("earlier", before), ("parent", thumbnail)):
            result, fits[arm] = replay(frame, after, target)
            if result is None:
                return {"passed": False, "failed_fit": arm, "fits": fits, "geometry": geometry}
            frames[arm] = result
            files[f"{key}-{arm}"] = save(out / f"{key}-{arm}.png", result)
        boards[key] = frames
        error = np.abs(frames["earlier"].astype(np.int16) - frames["parent"])
        with np.load(source / "areas.npz") as masks:
            scores[key] = {"rgb8_mae": {zone: float(error[masks[zone]].mean())
                                        for zone in ("whole", "face", "pale")},
                           "fits": fits, "target_sha256": old["files"]["original"]}
    passed = all(max(row["rgb8_mae"].values()) <= 1 for row in scores.values())
    return {"passed": passed, "geometry": geometry, "targets": scores,
            "renders": files, "panel": panel(out / "compare.png", boards)}


def run(base, source, out, reverse=False):
    out.mkdir()
    projects = json.loads(read_frozen(ROOT / "reference-document-lineage-inputs.json", MANIFEST_SHA))
    trust, technical = context(), context(False)
    fixtures, assets = {}, {}
    for name in sorted(FIXTURES, reverse=reverse):
        payload = (source / name).read_bytes()
        size, expected = FIXTURES[name]
        git_blob = sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()
        if len(payload) != size or git_blob != expected:
            raise ValueError(f"Published fixture changed: {name}")
        key = name.removeprefix(PREFIX).removesuffix(".jpg")
        assets[key] = payload
        fixtures[key], candidate = evidence(payload, technical, fixture=True)
        fixtures[key]["trusted_check"] = evidence(payload, trust)[0]
        fixtures[key]["sha256"] = digest(payload)
        if key == "CA":
            preview = candidate
    names = {name for name, row in fixtures.items() if row["accepted"]}
    if names != {"CA"} or any(row["trusted_check"]["accepted"] for row in fixtures.values()):
        raise ValueError(f"Expected fixture verification distinction failed: {sorted(names)}")
    geometry, arrays = comparison(assets["A"], assets["CA"], preview)
    grade = grade_fixture(base, out, arrays) if geometry["matched"] else None

    rows = {}
    for name in sorted(projects, reverse=reverse):
        pair = projects[name]
        before = read_frozen(base / pair["earlier"]["file"], pair["earlier"]["sha256"])
        after = read_frozen(base / pair["later"]["file"], pair["later"]["sha256"])
        result, thumbnail = evidence(after, trust)
        old, _ = evidence(before, trust)
        check = comparison(before, after, thumbnail)[0] if thumbnail else None
        rows[name] = {"family": pair["family"], "earlier": old, "later": result, "parent_check": check}
    groups = {row["family"] for row in rows.values()}
    verified = {group: sum(row["family"] == group and bool(row["parent_check"] and row["parent_check"]["matched"])
                           for row in rows.values()) for group in sorted(groups)}
    result = {"reader": c2pa.__version__, "fixtures": fixtures, "fixture_parent_check": geometry,
              "fixture_grade": grade, "project_assets": rows, "verified_by_family": verified,
              "ordinary_inputs_passed": all(verified.values()),
              "protocol_sha256": digest((ROOT / "reference-signed-parent-protocol.md").read_bytes())}
    (out / "results.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Fixture parent admission:", geometry)
    print("Technical grade accepted:", grade and grade["passed"])
    print("Project edited files with verified parent:", sum(verified.values()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for argument in ("base", "source", "out"):
        parser.add_argument(argument, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
