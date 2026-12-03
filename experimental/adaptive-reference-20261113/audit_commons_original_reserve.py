"""Verify frozen Commons originals without scoring, selecting a model, or writing previews."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha1, sha256
from itertools import combinations
import json
from pathlib import Path

from PIL import Image

from audit_commons_portrait_reserve import stable
from probe_pst50_reserve_fingerprints import cached_consumed, distance, fingerprint, load_entries, local_consumed


SOURCE_LISTS = {
    "portrait": ("commons-portrait-reserve-a", "737f474efc7bbcdf3b8b879a88f656baa05625989b7ff6601b16c95db435b16f"),
    "interior": ("commons-interior-reserve-a", "4c81961d039ff8b9f120116021858ccd3b8e3f0fd6aa978a322ee301461cce45"),
}
PHASH_ALERT_DISTANCE = 6
TOTAL_BYTES = 103_922_959


def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")


def frozen_rows(base):
    rows = {}
    for kind, (folder, expected) in SOURCE_LISTS.items():
        payload = (base / folder / "source-candidates.json").read_bytes()
        if sha256(payload).hexdigest() != expected:
            raise ValueError(f"Unverified source list: {kind}")
        for group in json.loads(payload):
            representative = group["representative"]
            matching = [record for record in group["members"] if record["pageid"] == representative]
            if len(matching) != 1 or representative in rows:
                raise ValueError(f"Unexpected source: {representative}")
            rows[representative] = dict(matching[0], kind=kind, source_group=[r["pageid"] for r in group["members"]])
    if Counter(row["kind"] for row in rows.values()) != {"portrait": 21, "interior": 9}:
        raise ValueError("Unexpected number of frozen representatives")
    if sum(row["bytes"] for row in rows.values()) != TOTAL_BYTES:
        raise ValueError("The planned archive size changed")
    return rows


def observed(path, source):
    raw = path.read_bytes()
    if len(raw) != source["bytes"] or sha1(raw).hexdigest() != source["sha1"]:
        raise ValueError(f"Unverified image bytes: {path.name}")
    with Image.open(path) as image:
        orientation = image.getexif().get(274, 1)
        size_for_display = image.size[::-1] if orientation in {5, 6, 7, 8} else image.size
        if image.format not in {"JPEG", "MPO"} or size_for_display != (source["width"], source["height"]):
            raise ValueError(f"Unexpected JPEG header: {path.name}")
        container = image.format
        frames = getattr(image, "n_frames", 1)
        gain_map_marker = False
        if container == "MPO":
            for frame in range(frames):
                image.seek(frame)
                gain_map_marker |= any(
                    type_ == "APP1" and b"HDRGainMap" in payload for type_, payload in image.applist
                )
    result = dict(fingerprint(path), container=container, frame_count=frames, gain_map_marker=gain_map_marker)
    if sha256(raw).hexdigest() != result["bytes_sha256"]:
        raise ValueError(f"Image changed while being decoded: {path.name}")
    return result


def fingerprint_alert(first, second):
    gap = distance(first["fingerprints"], second["fingerprints"])
    if gap <= PHASH_ALERT_DISTANCE or first["pixels_sha256"] == second["pixels_sha256"]:
        return {"minimum_hamming": gap, "exact_pixels": first["pixels_sha256"] == second["pixels_sha256"]}
    return None


def depicts_sources(folder, expected):
    metadata = (folder / "structured-data.json").read_bytes()
    response = json.loads(metadata)
    if response.get("success") != 1 or set(response["entities"]) != {f"M{id_}" for id_ in expected}:
        raise ValueError("Structured data not matched to the frozen set")
    entities = {}
    for name, data in response["entities"].items():
        labels = set()
        for record in data.get("statements", {}).get("P180", []):
            if record.get("rank") == "deprecated":
                continue
            value = record["mainsnak"].get("datavalue", {}).get("value")
            if isinstance(value, dict) and isinstance(value.get("numeric-id"), int):
                labels.add(value["id"])
        entities[int(name[1:])] = sorted(labels)
    return entities, sha256(metadata).hexdigest()


def review_groups(sources, pairs, depicts_links):
    groups = {source: {source} for source in sources}
    linked = [entry["pair"] for entry in pairs]
    linked.extend(
        (first, second) for entry in depicts_links
        for first, second in [entry["pair"]]
        if stable(sources[first]["author"]) == stable(sources[second]["author"])
    )
    for first, second in linked:
        union = groups[first] | groups[second]
        for key in union:
            groups[key] = union
    return sorted(sorted(group) for group in {frozenset(members) for members in groups.values()})


def run(base, intake, output, reverse):
    rows = frozen_rows(base)
    order = sorted(rows, reverse=reverse)
    depicts, depicts_sha = depicts_sources(intake, rows)
    checked = {}
    missing = []
    for key in order:
        path = intake / "originals" / f"{key}.jpg"
        if not path.is_file():
            missing.append(key)
            continue
        checked[key] = observed(path, rows[key])

    previous_local = local_consumed(load_entries())
    previous_cached = cached_consumed()
    previous = dict(previous_local)
    for _, (name, phash, pixels) in previous_cached.items():
        previous[name] = dict(fingerprints=[phash], pixels_sha256=pixels)

    cross, within, depicts_links = [], [], []
    for key, observation in sorted(checked.items()):
        for label, earlier in sorted(previous.items()):
            alert = fingerprint_alert(observation, earlier)
            if alert:
                cross.append(dict(pageid=key, development=label, **alert))
    for first, second in combinations(sorted(rows), 2):
        # P180 may be an object, a type of clothing, or a named person. A hit is only a review clue.
        if common := sorted(set(depicts[first]).intersection(depicts[second])):
            depicts_links.append(dict(pair=[first, second], shared_qids=common))
    for first, second in combinations(sorted(checked), 2):
        alert = fingerprint_alert(checked[first], checked[second])
        if alert:
            within.append(dict(pair=[first, second], **alert))

    provisional_groups = review_groups(rows, within, depicts_links)
    output.mkdir()
    write(output / "receipt.json", dict(
        source_list_sha256={kind: info[1] for kind, info in SOURCE_LISTS.items()}, depicted_source_sha256=depicts_sha,
        sources=rows, portraits_and_interiors=checked, missing=sorted(missing), within=within, cross=cross,
        structured_values=depicts, shared_structured_values=depicts_links, provisional_groups=provisional_groups,
    ))
    write(output / "summary.json", dict(
        requested=len(rows), local_originals=len(checked), missing=len(missing),
        per_kind=Counter(rows[key]["kind"] for key in checked),
        bytes_verified=sum(rows[key]["bytes"] for key in checked),
        decoded_exact_photographs=len({r["pixels_sha256"] for r in checked.values()}),
        primary_image_containers=Counter(row["container"] for row in checked.values()),
        auxiliary_gain_map_markers=sum(row["gain_map_marker"] for row in checked.values()),
        development_index_entries=len(previous), development_local_entries=len(previous_local),
        development_cached_unique_entries=len(previous_cached), source_list_sha256={kind: entry[1] for kind, entry in SOURCE_LISTS.items()},
        within_perceptual_alerts=len(within), development_perceptual_alerts=len(cross),
        candidates_with_structured_depictions=sum(bool(tags) for tags in depicts.values()),
        shared_structured_depictions=len(depicts_links), raw_structured_sha256=depicts_sha,
        sealed_receipt_sha256=sha256((output / "receipt.json").read_bytes()).hexdigest(),
        provisional_source_groups=len(provisional_groups), final_evaluation_pairs=0, images_scored=0,
    ))
    print(f"Verified {len(checked)} originals against {len(previous)} indexed development images.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "intake", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
