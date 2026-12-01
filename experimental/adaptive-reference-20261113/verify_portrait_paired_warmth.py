"""Verify archived and replayed PNGs, basic controls, and scores from disk."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from probe_global_warm_light_look_overlap import cohorts
from probe_gros_portrait_light_transfer import masks
from probe_portrait_published_edits import LUMA, source_areas
from probe_portrait_paired_warmth import ARCHIVE, read_export
from probe_target_mirror_chroma import checked_json, checked_rgb, digest


def identical_tree(first, second):
    left, right = [{p.relative_to(folder): digest(p) for p in folder.rglob("*") if p.is_file()}
                   for folder in (first, second)]
    if left != right:
        raise ValueError("Replays differ")
    return len(left)


def load_frames(folder, record, original):
    items = {mode: {role: read_export(folder / f"{mode}-{role}.png", sha, original.shape)
                    for role, sha in hashes.items()} for mode, hashes in record["files"].items()}
    if digest(folder / "comparison.png") != record["board"]:
        raise ValueError("Changed comparison board")
    for role, full in items["13"].items():
        expected = (original.astype(float) + full) / 2
        error = np.abs(items["half"][role] - expected)
        if error.max() > .5:
            raise ValueError("Half-strength PNG has the wrong midpoint")
    return items


def verify_author(base, out, data):
    region_map = {"gros": cohorts(base)["gros"][3], "linus": None}
    for family, record in data["cases"].items():
        original = checked_rgb(base / "portrait-white-balance-choice-a" / "inputs" / f"{family}.png",
                               record["target_sha"])
        areas = region_map[family] if family == "gros" else source_areas(original)
        frames = load_frames(out / "authored" / family, record, original)
        np.testing.assert_array_equal(frames["paired"]["base"], original)
        for mode, versions in frames.items():
            warm = versions["warm"]
            for zone, mask in areas.items():
                edit = np.subtract(warm[mask], versions["base"][mask], dtype=np.int16)
                shift = np.subtract(warm[mask], original[mask], dtype=np.int16)
                clipped = np.any((warm[mask] == 255) & (original[mask] < 255), axis=1).mean()
                measured = np.array([(edit[:, 0] - edit[:, 2]).mean(),
                                     np.abs(np.sum(shift * LUMA, axis=1)).mean(),
                                     np.sum(shift * LUMA, axis=1).mean(), clipped])
                row = record["regions"][mode][zone]
                np.testing.assert_allclose(measured, [row[key] for key in
                    ("warm_rb", "luma_mae", "luma_signed", "new_clip_fraction")], atol=1e-5)
        scored = record["regions"]
        success = (record["trace"]["status"] == "replayed" and scored["paired"]["whole"]["new_clip_fraction"] <= .01
                   and all(row["warm_rb"] >= 1
                           and row["luma_mae"] < min(scored[mode][zone]["luma_mae"] for mode in ("13", "half"))
                           for zone, row in scored["paired"].items() if zone.startswith(("cheek", "screen"))))
        assert success == record["passed"]


def verify_controlled(base, out, cases):
    root = base / "gros-portrait-light-transfer-v1"
    ledger = checked_json(root / "results.json", ARCHIVE)
    path = Path(__file__).with_name("gros-portrait-light-regions.json")
    coords = checked_json(path, ledger["regions_sha256"])
    assert set(cases) == {f"{a}-from-{b}" for a in ("01", "02", "03")
                          for b in ("01", "02", "03") if a != b}
    for name, record in cases.items():
        target, _, donor = name.split("-")
        original = checked_rgb(root / "guides" / f"{target}-cold.png",
                               ledger["admission"][target]["guide_sha256"]["cold"])
        expected = read_export(root / name / "expected.png", record["inputs"]["truth"], original.shape)
        areas = masks(coords[target]["cold"], coords["screen"], original.shape[:2])
        frames = load_frames(out / "controlled" / name, record, original)
        kept = all(np.array_equal(frames["paired"][role], original) for role in ("cold", "warm"))
        assert kept == record["identity"]
        wrong = record["wrong"]
        fallback = read_export(root / f"{target}-from-{wrong['person']}" / "spatial13-cold.png",
                               wrong["fallback_sha"], original.shape)
        rejected = wrong["trace"]["status"] == "geometry" and np.array_equal(frames["stress"]["wrong"], fallback)
        assert rejected == record["wrong_rejected"]
        assert set(areas) == {"whole", "cheek_left", "cheek_right", "screen_left", "screen_right"}
        for mode in ("13", "half", "paired"):
            passed = []
            for zone, area in areas.items():
                cold, warm, styled = (frames[mode][r][area].astype(float) for r in ("cold", "warm", "matched"))
                want = expected[area].astype(float) - original[area]
                delta = styled - cold
                projection = np.sum(want * delta) / np.sum(want * want)
                rgb, relit = np.abs(delta - want).mean(), np.abs(warm - cold).mean()
                row = record["scores"][mode]["regions"][zone]
                np.testing.assert_allclose([projection, rgb, relit],
                    [row["style"]["projection"], row["style"]["response_mae"], row["relit_delta_mae"]])
                off_error = np.abs(cold - original[area]).mean()
                on_error = np.abs(styled - expected[area]).mean()
                np.testing.assert_allclose([off_error, on_error],
                    [row["style"]["off_matches_original_mae"], row["style"]["on_matches_authored_mae"]])
                passed.append(.75 <= projection <= 1.25 and max(rgb, off_error, on_error) <= 3)
            assert all(passed) == record["scores"][mode]["passed"]
        is_positive = (ledger["admission"][donor]["qualified"] and kept
                       and record["traces"]["matched"]["status"] == "replayed"
                       and record["scores"]["paired"]["passed"])
        assert is_positive == record["passed"]


def run(base, left, right):
    number = identical_tree(left, right)
    sha = digest(left / "results.json")
    report = checked_json(left / "results.json", sha)
    verify_author(base, left, report["authored"])
    verify_controlled(base, left, report["controlled"])
    counts = report["counts"]
    assert counts["real"] == sum(row["passed"] for row in report["authored"]["cases"].values())
    cases = report["controlled"].values()
    assert counts["controlled"] == sum(row["passed"] for row in cases)
    assert counts["wrong_rejected"] == sum(row["wrong_rejected"] for row in cases)
    assert counts["identity"] == sum(row["identity"] for row in cases)
    assert counts["lost_old"] == sum(row["scores"]["13"]["passed"] and not row["passed"] for row in cases)
    assert counts["relight_replayed"] == sum(row["relight"]["status"] == "replayed" for row in cases)
    assert counts["exposure_replayed"] == sum(row["trace"]["status"] == "replayed"
                                              for row in report["exposure"].values())
    assert report["continue_route"] == (counts["real"] == 2 and counts["controlled"] >= 5
        and counts["lost_old"] == 0 and counts["wrong_rejected"] == counts["identity"] == len(cases))
    print(f"Verified {number} byte-identical files and recomputed regional gates. Results SHA-256 {sha}.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "left", "right"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
