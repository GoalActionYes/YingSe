"""Audit REPID's fixed same-photo temperature preference release."""

from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path, PurePosixPath
import re
from statistics import mean
from urllib.parse import unquote, urlsplit


TEMPS = ("original", "temp+25", "temp-25", "temp+50", "temp-50",
         "temp+75", "temp-75", "temp+100", "temp-100")
LABELS = ("LEFT", "RIGHT", "BOTH")
EXPECTED_VOTES = 25
TSV_SHA = "d35512d4acc2a0d6925f9bec93cb879a2d7ba13bbcaabf11806e158a95b5ed0a"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_rows(path, delimiter=","):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream, delimiter=delimiter)


def image_key(raw_url):
    image = PurePosixPath(unquote(urlsplit(raw_url).path))
    if image.parent.name not in TEMPS or not re.match(r"^a\d{4}-", image.stem):
        raise ValueError("Unexpected photo or temperature identity")
    return image.stem, image.parent.name


def approved_votes(path):
    excluded = Counter()
    records = {}
    for row in read_rows(path, "\t"):
        if row["ASSIGNMENT:status"] != "APPROVED":
            excluded["other_status" if row["ASSIGNMENT:status"] else "blank_status"] += 1
            continue
        if row["GOLDEN:result"].strip():
            excluded["golden"] += 1
            continue
        original, left = image_key(row["INPUT:image_left"])
        other, right = image_key(row["INPUT:image_right"])
        choice = row["OUTPUT:result"]
        if original != other or left == right or choice not in LABELS:
            raise ValueError("Invalid approved comparison")
        records.setdefault((original, left, right), Counter())[choice] += 1
    return records, dict(excluded)


def photograph_subjects(index):
    rows = re.findall(
        r'<img src="img/thmb_c/([^"\r\n]+)\.jpg"[^>]*></a></td>[\s\S]*?Subject:<br>([^<]+)</td>',
        index.read_text(encoding="utf-8"),
    )
    if len(rows) != 5000 or len(dict(rows)) != 5000:
        raise ValueError("Unexpected FiveK source index")
    return dict(rows)


def check_aggregates(file, votes):
    found = set()
    aggregation_matches = Counter()
    for row in read_rows(file):
        identifier = PurePosixPath(row["name"]).stem
        key = (identifier, row["left"], row["right"])
        if key in found or key not in votes:
            raise ValueError("Unmatched or duplicated author entry")
        found.add(key)
        counts = votes[key]
        actual = float(row["mos"])
        for label in ("LEFT", "RIGHT"):
            expected = (counts[label] + counts["BOTH"]/2)/EXPECTED_VOTES
            if abs(actual-expected) < 1e-7:
                aggregation_matches[label] += 1
    if found != set(votes):
        raise ValueError("Missing author summaries")
    return dict(aggregation_matches)


def summarise(rows):
    wins = Counter("modified" if v["modified"] > v["original"]
                   else "original" if v["original"] > v["modified"] else "tie" for v in rows)
    strong = [v for v in rows if v["decisive"] >= 15 and v["modified"]*3 >= v["decisive"]*2]
    decisive = [v["modified"]/v["decisive"] for v in rows if v["decisive"]]
    return {
        "photos": len(rows),
        "all_votes": {name: sum(v[name] for v in rows) for name in ("original", "modified", "tie")},
        "photo_majority": {name: wins[name] for name in ("original", "modified", "tie")},
        "mean_modified_fraction_decisive": mean(decisive) if decisive else None,
        "strong_cases": strong,
    }


def run(vote_path, aggregate, index, output):
    if digest(vote_path) != TSV_SHA:
        raise ValueError("Unexpected version of the REPID votes")
    votes, excluded = approved_votes(vote_path)
    subjects = photograph_subjects(index)
    originals = sorted({key[0] for key in votes})
    pair_states = {(source, *sorted((left, right))) for source, left, right in votes}
    all_choices = {tuple(sorted(pair)) for pair in combinations(TEMPS, 2)}
    expected = {(source, *pair) for source in originals for pair in all_choices}
    if (len(originals) != 19 or pair_states != expected or len(votes) != len(expected)
            or any(sum(counts.values()) != EXPECTED_VOTES for counts in votes.values())):
        raise ValueError("Incomplete or inconsistent temperature comparisons")
    if not all(name in subjects for name in originals):
        raise ValueError("Missing source identities in the FiveK index")

    aggregation = check_aggregates(aggregate, votes)
    comparisons = {temperature: [] for temperature in TEMPS[1:]}
    for (source, left, right), counts in sorted(votes.items()):
        if "original" not in (left, right):
            continue
        identity_on_left = left == "original"
        temperature = right if identity_on_left else left
        identity_votes = counts["LEFT" if identity_on_left else "RIGHT"]
        change_votes = counts["RIGHT" if identity_on_left else "LEFT"]
        comparisons[temperature].append({
            "source": source, "people": subjects[source] == "person(s)",
            "original_on_left": identity_on_left, "original": identity_votes,
            "modified": change_votes, "tie": counts["BOTH"], "decisive": change_votes+identity_votes,
        })
    summary = {temp: {"whole": summarise(rows),
                      "people": summarise([row for row in rows if row["people"]]),
                      "original_on_left": sum(row["original_on_left"] for row in rows)}
               for temp, rows in comparisons.items()}
    light = [summary[mode]["whole"]["strong_cases"] for mode in ("temp+25", "temp-25")]
    report = {
        "source_sha256": {"votes": TSV_SHA, "aggregate": digest(aggregate), "index": digest(index)},
        "photos": len(originals), "people": sum(subjects[name] == "person(s)" for name in originals),
        "author_pair_rows": len(votes), "approved_votes": sum(sum(row.values()) for row in votes.values()),
        "excluded": excluded, "aggregate_direction_matches": aggregation,
        "source_comparisons": comparisons, "summary": summary,
        "primary_rule_fails": any(len(rows) >= 2 and any(row["people"] for row in rows) for rows in light),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("votes", "aggregate", "index", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(args.votes, args.aggregate, args.index, args.output)
