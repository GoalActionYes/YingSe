"""Check whether the new MediaStorm catalogue resolves sealed PST50 families."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from hashlib import sha1, sha256
import json
from pathlib import Path, PurePosixPath


FILES = {
    "ground_truth.csv": "c5368d718fcf7e4c47c4af36c26a5e3fcfdd6d86",
    "videos.csv": "5fa4462f1e6193f6062a8f991e06140c19ce281c",
    "LICENSE": "fe463e0f7888bbf8b82e42d55f5743508ddafb7e",
    "README.md": "27e011d5cb65d2867f6cc57d688730e803f0712c",
}
PST_HASHES = {
    "index": "6d7b43361672af29da670a5681a19f009b44d9911535adaa629cd319ac139339",
    "containers": "3d374931c14aa51e1d186d004d849601b448e2be23e32e4db2698ef9cada05e6",
}
REVISION = "234a74607d82869c740eec0021584da5f4963eba"
CLASSES = {"rec709", "look", "flat"}


def read_metadata(folder):
    identity = {}
    tables = {}
    for name, blob in FILES.items():
        raw = (folder/name).read_bytes()
        if sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() != blob:
            raise ValueError(f"Unexpected MediaStorm Git blob: {name}")
        identity[name] = {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}
        if name.endswith(".csv"):
            tables[name] = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    return tables, identity


def read_pst(path, kind):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PST_HASHES[kind]:
        raise ValueError(f"Unexpected PST50 {kind}")
    return json.loads(raw)


def catalogue(rows, videos):
    real = {row["id"]: row for row in rows if row["subset"] == "real"}
    original = {key: row for key, row in real.items() if not row["graded_from"]}
    if len(real) != 407 or len(original) != 330 or set(original) != {row["id"] for row in videos}:
        raise ValueError("Incomplete MediaStorm real catalogue")
    groups = defaultdict(set)
    pairs = []
    for key, row in real.items():
        parent = row["graded_from"]
        if not parent:
            continue
        source = original[parent]
        if (row["look"] not in CLASSES or row["curve"] != "not_log"
                or row["camera_model"] != source["camera_model"]
                or (row["n_frames"], source["n_frames"]) != ("3", "3")):
            raise ValueError(f"Unverified parent or variant: {key}")
        encoding = (source["camera_model"], source["curve"], source["gamut"])
        groups[encoding].add(row["look"])
        pairs.append({"parent": parent, "graded": key, "category": row["look"],
                      "camera": encoding[0], "curve": encoding[1], "gamut": encoding[2]})
    if len(pairs) != 77 or len({pair["parent"] for pair in pairs}) != 77:
        raise ValueError("Unexpected MediaStorm derivative groups")
    mixed = [list(key) for key, values in sorted(groups.items()) if {"rec709", "look"} <= values]
    return sorted(pairs, key=lambda row: row["parent"]), mixed


def run(source, index, containers, output):
    tables, identity = read_metadata(source)
    variants = tables["ground_truth.csv"]
    videos = tables["videos.csv"]
    pairs, shared_encoding = catalogue(variants, videos)

    archive = read_pst(index, "index")
    pst_videos = [row for row in archive if row["path"].lower().endswith((".mov", ".mxf", ".mp4"))]
    prior = read_pst(containers, "containers")
    labels = {name: [label for track in video.get("timecodes", [])
                     for label in track.get("source_labels", []) if label]
              for name, video in prior["video"].items()}
    labels = {name: names for name, names in labels.items() if names}
    if len(labels) != 16 or len(pst_videos) != 41:
        raise ValueError("Unexpected frozen PST50 coverage")
    source_names = {label.casefold() for names in labels.values() for label in names}
    catalogue_values = {value.casefold() for rows in tables.values() for row in rows
                        for value in row.values() if value}
    catalogue_names = {PurePosixPath(row["file"]).stem.casefold() for row in videos}
    sizes = defaultdict(list)
    for video in videos:
        sizes[int(video["size_bytes"])].append(video["id"])
    same_bytes = [{"pst": row["path"], "candidates": sizes[row["size"]]}
                  for row in pst_videos if sizes.get(row["size"])]
    report = {
        "mediastorm_revision": REVISION, "mediastorm_files": identity,
        "pst_revision": prior["revision"], "pst_files": PST_HASHES,
        "pst_listed_video_files": len(pst_videos), "pst_named_original_video_files": len(labels),
        "pst_unique_labels": len(source_names), "mediastorm_original_video_files": len(videos),
        "ordinary_real_scene_source_fields": sum(bool(row["scene_source"]) for row in variants
                                                if row["subset"] == "real"),
        "source_name_hits": sorted(source_names & (catalogue_values | catalogue_names)),
        "same_file_sizes": same_bytes,
        "original_and_graded_pairs_by_class": dict(sorted(Counter(p["category"] for p in pairs).items())),
        "camera_encoding_with_both_rec709_and_look": shared_encoding,
        "paired_clips": pairs,
    }
    with output.open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for field in ("source", "index", "containers", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    run(args.source, args.index, args.containers, args.output)
