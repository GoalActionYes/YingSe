"""Compare disjoint portions of a published color/sepia image pair."""
from argparse import ArgumentParser
import json
from pathlib import Path
from time import monotonic

from probe_reference_toned_monochrome import (
    AUTHOR_CROP, CHECKPOINT, SOURCES, STRENGTH, SpatialEngine, brightness, classify,
    digest, finish_spatial, panel, predict, read, save, score,
)


PROTOCOL = Path(__file__).with_name("reference-toned-monochrome-author-holdout-protocol.md")


def run(base, out, reverse):
    started = monotonic()
    asset, identity = SOURCES["author"]
    page = read(base / asset, identity)
    x0, y0, x1, y1 = AUTHOR_CROP
    original = page[: y1 - y0, x0:x1]
    authored = page[y0:y1, x0:x1]
    halves = {"left": slice(0, 607), "right": slice(639, 1246)}
    if original.shape != (794, 1246, 3) or authored.shape != original.shape:
        raise ValueError("Unexpected author sheet geometry")
    engine = SpatialEngine("multiref-v1")
    if engine.checkpoint_sha != CHECKPOINT:
        raise ValueError("Baseline checkpoint changed")
    out.mkdir()
    boards, results = {}, {}
    for target_side in sorted(halves, reverse=reverse):
        reference_side = "left" if target_side == "right" else "right"
        reference = authored[:, halves[reference_side]]
        target = original[:, halves[target_side]]
        expected = finish_spatial(target, authored[:, halves[target_side]], STRENGTH)
        standard = finish_spatial(target, engine.prepare(target, reference).apply(target), STRENGTH)
        evidence, curve = classify(reference)
        candidate = standard
        if curve is not None:
            candidate = finish_spatial(target, predict(brightness(target), *curve, taper_highlights=True), STRENGTH)
        width, height = target.shape[1], target.shape[0]
        quadrants = ((0, 0, width // 2, height // 2), (width // 2, 0, width, height // 2),
                     (0, height // 2, width // 2, height), (width // 2, height // 2, width, height))
        views = {"reference": reference, "original": target, "13 baseline": standard,
                 "candidate": candidate, "authored 80 pct": expected}
        boards[target_side] = views
        for label, frame in views.items():
            save(out / f"{target_side}-{label.replace(' ', '-')}.png", frame)
        # The reused scorer puts the four boxes under its portrait-region keys.
        # The report uses the actual quadrant names, independent of those keys.
        comparisons = {}
        for label, frame in (("baseline", standard), ("candidate", candidate)):
            reading = score(frame, target, expected, quadrants)
            reading["regions"] = dict(zip(("all", "upper_left", "upper_right", "lower_left", "lower_right"),
                                           reading["regions"].values(), strict=True))
            comparisons[label] = reading
        results[target_side] = {"reference_side": reference_side, "reference_test": evidence,
                                "scores": comparisons}
    panel(out / "comparison.png", {name: boards[name] for name in sorted(boards)})
    eligible = all(row["reference_test"]["admitted"] and row["scores"]["candidate"]["passes"]
                   for row in results.values())
    receipt = {"protocol_sha256": digest(PROTOCOL), "source_sha256": identity, "checkpoint": CHECKPOINT,
               "results": results, "eligible": eligible,
               "png_sha256": {path.name: digest(path) for path in sorted(out.glob("*.png"))}}
    elapsed = monotonic() - started
    if elapsed > 120:
        raise TimeoutError("Author holdout exceeded its budget")
    (out / "results.json").write_text(json.dumps(receipt, indent=2, sort_keys=True, allow_nan=False) + "\n",
                                     encoding="utf-8")
    print({key: row["reference_test"]["admitted"] for key, row in results.items()},
          f"eligible={eligible}; {elapsed:.2f} seconds", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reverse", action="store_true")
    run(**vars(parser.parse_args()))
