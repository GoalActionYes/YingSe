"""Audit scene-specific preferences on fixed PPSD edits without fetching photographs."""
import argparse
from collections import Counter, defaultdict
from hashlib import md5, sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
from time import monotonic
from zipfile import ZipFile

from sample_ppr_remote_zip import RemoteZip


PHOTO_ID = "1ZlrPUh6Rn_fwIA0t8JdLAcmg1n8ihMT6"
PHOTO_SIZE = 1_397_006_401
RESPONSES_ID = "1R21XEfrX7TfEcvgu2loc5hXNo4HD2h6T"
RESPONSES_SIZE = 2_728_259
RESPONSES_MD5 = "74e6fd54cf62833c06ef293c67b567c7"
PHOTO_MEMBER = re.compile(r"src/(D[12])/(D[12])-([0-9]{5})_([0-3])\.jpg")
SCENE = re.compile(r"D2-([0-9]{5})")
EDIT_STYLES = ("1", "2", "3")
MIN_DECISIVE = 10


def census(archive):
    photos = {}
    files = [info for info in archive.infolist() if not info.is_dir()]
    for info in files:
        match = PHOTO_MEMBER.fullmatch(info.filename)
        if match is None:
            continue
        group, name_group, scene, style = match.groups()
        key = group, scene, style
        if group != name_group or key in photos or info.file_size <= 0:
            raise ValueError("Unreliable scene identity in the photo directory")
        photos[key] = info.file_size, info.CRC
    groups = {group: {scene for item, scene, _ in photos if item == group} for group in ("D1", "D2")}
    if not groups["D1"] or groups["D1"] != groups["D2"]:
        raise ValueError("Missing or unmatched scene suffixes")
    for group, scenes in groups.items():
        expected = {(group, scene, style) for scene in scenes for style in ("0", *EDIT_STYLES)}
        if not expected <= photos.keys():
            raise ValueError(f"Incomplete original or grade identities for {group}")
    exact_baselines = sum(photos["D1", scene, "0"] == photos["D2", scene, "0"] for scene in groups["D2"])
    source_record_members = sum(
        PurePosixPath(info.filename).suffix.lower() in (".txt", ".md", ".csv", ".json", ".xml")
        for info in files
    )
    return groups["D2"], {
        "total_media_archive_members": len(files),
        "D1_and_D2_shared_scene_suffixes": len(groups["D2"]),
        "D1_and_D2_baselines_matching_size_and_crc": exact_baselines,
        "source_record_members": source_record_members,
    }


def processed_votes(archive, scenes):
    ballots = defaultdict(Counter)
    sessions = [
        info for info in archive.infolist()
        if PurePosixPath(info.filename).parts[:2] == ("responses", "processed")
        and PurePosixPath(info.filename).suffix == ".json"
    ]
    if not sessions or len({info.filename for info in sessions}) != len(sessions):
        raise ValueError("Missing or duplicated processed session files")
    for session in sessions:
        for scene_id, pair in json.loads(archive.read(session)).items():
            match = SCENE.fullmatch(scene_id)
            if match is None:
                continue
            scene = match[1]
            winner, loser = pair["prefer"], pair["non_prefer"]
            if scene not in scenes or winner == loser or any(v not in ("0", *EDIT_STYLES) for v in (winner, loser)):
                raise ValueError("Invalid D2 scene or comparison")
            if "0" in (winner, loser):
                style = loser if winner == "0" else winner
                ballots[scene, style]["original" if winner == "0" else "edited"] += 1
    return ballots, len(sessions)


def raw_skip_counts(archive, scenes):
    results = defaultdict(Counter)
    with archive.open("responses/raw/votes_items.jsonl") as stream:
        for line in stream:
            row = json.loads(line)
            if row["collection"] != "D2":
                continue
            scene = SCENE.fullmatch(row["scene_id"])
            lesser, greater = sorted((row["left_style"], row["right_style"]))
            choice = row["choice"]
            if not scene or scene[1] not in scenes or lesser == greater or not 0 <= lesser < greater <= 3:
                raise ValueError("Unrecognized source ballot scene or styles")
            if choice not in ("left", "right", "skip"):
                raise ValueError("Unrecognized source choice")
            if lesser == 0:
                results[scene[1], str(greater)]["cannot_compare" if choice == "skip" else "decisive"] += 1
    return results


def evaluate(scenes, ballots, raw):
    rules = {}
    for style in EDIT_STYLES:
        counts = Counter()
        total = Counter()
        for scene in sorted(scenes):
            original = ballots[scene, style]["original"]
            edited = ballots[scene, style]["edited"]
            decisive = original + edited
            total.update(original=original, edited=edited, **raw[scene, style])
            if not decisive:
                status = "unobserved"
            elif decisive < MIN_DECISIVE:
                status = "below_minimum"
            elif original * 3 >= decisive * 2:
                status = "original_clear"
            elif edited * 3 >= decisive * 2:
                status = "edited_clear"
            else:
                status = "no_clear_majority"
            counts[status] += 1
            counts["tied"] += bool(decisive and original == edited)
        rules[style] = {
            "processed_original_votes": total["original"],
            "processed_edited_votes": total["edited"],
            "raw_decisive_records": total["decisive"],
            "raw_cannot_compare_records": total["cannot_compare"],
            "scene_counts": {key: counts[key] for key in (
                "unobserved", "below_minimum", "original_clear", "edited_clear", "no_clear_majority", "tied")},
            "scene_reversal_gate": min(counts["original_clear"], counts["edited_clear"]) >= 2,
        }
    return rules


def main(output, local_responses=None):
    budget = {"start": monotonic(), "bytes": 0, "requests": []}
    photos = RemoteZip("photos", PHOTO_ID, PHOTO_SIZE, budget)
    with ZipFile(photos) as archive:
        scenes, catalog = census(archive)
    if local_responses is None:
        responses = RemoteZip("responses", RESPONSES_ID, RESPONSES_SIZE, budget)
        data = responses.read()
    else:
        data = local_responses.read_bytes()
    if len(data) != RESPONSES_SIZE or md5(data).hexdigest() != RESPONSES_MD5:
        raise ValueError("Response ZIP does not match its published identity")
    with ZipFile(BytesIO(data)) as archive:
        ballots, files = processed_votes(archive, scenes)
        raw = raw_skip_counts(archive, scenes)
    report = {
        "catalog": catalog,
        "response_identity_sha256": sha256(data).hexdigest(),
        "processed_session_files": files,
        "styles": evaluate(scenes, ballots, raw),
        "photo_directory_transferred_bytes": sum(
            request["bytes"] for request in budget["requests"] if request["role"] == "photos"),
    }
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--local-responses", type=Path)
    args = parser.parse_args()
    main(args.output, args.local_responses)
