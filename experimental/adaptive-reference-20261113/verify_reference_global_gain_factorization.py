"""Audit rendered RGB8 images, fixed luma, and the new matched portrait comparisons."""

from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from verify_clemons_frontal_warmth import BOUNDS, rgb, verify_zone
from verify_xy_grid_chroma import WEIGHTS, digest, files, verify_author


ARCHIVES = {"workbench": "warmth-development-workbench-b", "clemons": "clemons-frontal-warmth-a",
            "author": "portrait-white-balance-choice-a"}


def read_exports(base, first, report):
    checks = {}
    for kind, group in report["exports"].items():
        summary = dict(photos=0, changed=0, no_coverage=0, max_luma=0.)
        for name, variants in group.items():
            for state, item in variants.items():
                path = Path(name) / f"{state}.png"
                old = rgb(base / ARCHIVES[kind] / "13/cases" / path, item["baseline"])
                new = rgb(first / kind / path, item["output"])
                assert old.shape == new.shape
                luma = float(np.abs((new-old) @ WEIGHTS).max() / 10000)
                assert luma <= .5
                np.testing.assert_allclose(luma, item["max_luma_error"], rtol=0, atol=1e-5)
                if not item["applied"]:
                    np.testing.assert_array_equal(new, old)
                summary["photos"] += 1
                summary["changed"] += item["applied"]
                summary["no_coverage"] += item["gain"] is None
                summary["max_luma"] = max(summary["max_luma"], luma)
        checks[kind] = summary
    assert [checks[name]["photos"] for name in ARCHIVES] == [80, 40, 4]
    return checks


def verify_clemons(base, out, report, bounds):
    study = base / ARCHIVES["clemons"]
    receipt = json.loads((study / "exports.json").read_bytes())["13"]
    portraits = base / ARCHIVES["author"] / "inputs"
    summary = {}
    for name, groups in report["clemons"].items():
        target = rgb(portraits / f"{name}.png", receipt["targets"][name])
        summary[name] = {}
        for group, arms in groups.items():
            summary[name][group] = {}
            for arm, zones in arms.items():
                frames = {}
                for capture in sorted(next(iter(zones.values()))["styles"]):
                    frames[capture] = {}
                    for state in ("off", "on"):
                        role = f"{capture}-{state}"
                        item = report["exports"]["clemons"][name][role]
                        source, version = (study / "13/cases", "baseline") if arm == "baseline" else (out / "clemons", "output")
                        frames[capture][state] = rgb(source / name / f"{role}.png", item[version])
                summary[name][group][arm] = {zone: verify_zone(frames, target, name, zone, row, bounds)
                                              for zone, row in zones.items()}
    return summary


def run(base, first, second, destination):
    contents = files(first)
    assert contents == files(second) and len(contents) == 134
    report = json.loads((first / "results.json").read_bytes())
    assert report["strength"] == .8
    for key, name in (("script", "probe_reference_global_gain_factorization.py"),
                      ("protocol", "reference-global-gain-factorization-protocol.md")):
        assert report[key] == digest(Path(__file__).with_name(name))
    checks = read_exports(base, first, report)
    bounds = json.loads(BOUNDS.read_bytes())
    clemons = verify_clemons(base, first, report, bounds)
    for name, zones in report["author"].items():
        archive = base / ARCHIVES["author"]
        recorded = {zone: dict(row, common_coverage=row["coverage"], flat_chroma=row["candidate"])
                    for zone, row in zones.items()}
        frames = {role: (rgb(archive / "13/cases" / name / f"{role}.png", item["baseline"]),
                         rgb(first / "author" / name / f"{role}.png", item["output"]))
                  for role, item in report["exports"]["author"][name].items()}
        verify_author(frames, bounds, name, recorded)
    summary = dict(scope="Consumed development cases; no product promotion", identical_files=len(contents),
                   checks=checks, gates=report["gates"], results_sha256=contents["results.json"],
                   workbench=report["workbench"], clemons=clemons, author=report["author"], input_pairs=report["input_pairs"],
                   script=report["script"], protocol=report["protocol"], verifier=digest(Path(__file__)))
    with destination.open("x", encoding="utf-8") as file:
        file.write(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(dict(files=len(contents), checks=checks, gates=report["gates"])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("base", "first", "second", "destination"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.base, args.first, args.second, args.destination)
