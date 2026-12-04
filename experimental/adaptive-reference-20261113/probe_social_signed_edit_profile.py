
"""Audit signed edit profiles and linked previews on frozen social-export JPEGs."""
from argparse import ArgumentParser
from hashlib import sha1
from io import BytesIO
import json
from pathlib import Path

import c2pa

from probe_reference_signed_parent import FIXTURES, ROOT, comparison, context, digest, read_frozen

SOURCE_SHA = "3d2fb93109f5698dd689bf5e8a57d4797b91707f624e8f8f0853cb5120a9eb55"
OFFICIAL = "62673a9e68e30f953eda65b4171e980ee111e1f12385989b1230fdfe787bfae8"
INTERIM = "db57e50b9bd4e4c786cbb91f38fd85e2af6a9d5412438a8cddcc42688df07ae5"
INTERIM_EKU = "1044c30a906b0c9cbe28b4a4c0002ca56a718f0ae22b9af83238543a07d0e718"
LABELS = {"original.jpg": "original", "ST-WG.jpg": "Warm Gold", "ST-CN01.jpg": "Cinematic CN01"}
PLATFORMS = ("PRE", "FB", "TL", "TW")
FIELDS = ("com.adobe.acr", "com.adobe.acr.value", "com.adobe.tool")
EDIT_ACTIONS = {"c2pa.adjustedColor", "c2pa.color_adjustments", "c2pa.filtered"}
BINDING = {"claimSignature.validated", "assertion.dataHash.match"}


def blob_id(data):
    return sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def pinned_media(path, size, blob):
    data = path.read_bytes()
    if len(data) != size or blob_id(data) != blob:
        raise ValueError(f"Changed frozen media: {path.name}")
    return data


def root_context(path, checksum, purposes=None):
    anchor = {"trust_kind": "manifest", "trust_anchors": read_frozen(path, checksum).decode()}
    if purposes is not None:
        anchor["trust_config"] = read_frozen(purposes, INTERIM_EKU).decode()
    return c2pa.Context.from_dict({
        "core": {"allowed_network_hosts": []},
        "verify": {"remote_manifest_fetch": False, "ocsp_fetch": False, "verify_trust": True},
        "trust": {"anchors": [anchor]},
    })


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def action_profiles(events):
    result = {}
    for name, fields in (("full", FIELDS), ("partial", FIELDS[:1])):
        edits = []
        for event in events:
            parameters = event.get("parameters", {})
            action = event["action"]
            if action not in EDIT_ACTIONS and "com.adobe.acr" not in parameters:
                continue
            if parameters:
                edits.append(canonical([action, {field: parameters[field] for field in fields if field in parameters}]))
        result[name] = digest(canonical(sorted(edits)).encode()) if edits else None
    return result


def linked_preview(active, events):
    parents = active.get("ingredients", [])
    if not events or events[0]["action"] != "c2pa.opened":
        return None
    if len(parents) != 1 or parents[0].get("relationship") != "parentOf":
        return None
    refs = events[0].get("parameters", {}).get("ingredients", [])
    if len(refs) != 1 or refs[0].get("url", "").rsplit("/", 1)[-1] != parents[0].get("label"):
        return None
    return parents[0].get("thumbnail", {}).get("identifier")


def inspect(payload, ctx):
    try:
        with BytesIO(payload) as source, c2pa.Reader("image/jpeg", source, context=ctx) as reader:
            manifest = json.loads(reader.json())
            active = manifest["manifests"][manifest["active_manifest"]]
            validation = manifest.get("validation_results", {}).get("activeManifest", {})
            successes = {row["code"] for row in validation.get("success", [])}
            failures = {row["code"] for row in validation.get("failure", [])}
            state = manifest["validation_state"]
            embedded = reader.is_embedded()
            bound = (embedded and state in {"Valid", "Trusted"} and BINDING <= successes
                     and not failures.difference({"signingCredential.untrusted"}))
            trusted = bound and state == "Trusted" and "signingCredential.trusted" in successes and not failures
            action_lists = [a["data"].get("actions", []) for a in active.get("assertions", [])
                            if a["label"] in {"c2pa.actions", "c2pa.actions.v2"}]
            events = action_lists[0] if len(action_lists) == 1 else []
            row = {"embedded": embedded, "binding_ok": bound, "trusted": trusted, "state": state,
                   "binding_checks": sorted(BINDING & successes), "failures": sorted(failures),
                   "action_count": len(events), "action_types": sorted({e["action"] for e in events}),
                   "profiles": action_profiles(events) if bound else {}, "linked_preview": False}
            identifier = linked_preview(active, events) if bound else None
            if identifier:
                with BytesIO() as output:
                    reader.resource_to_stream(identifier, output)
                    preview = output.getvalue()
                return {**row, "linked_preview": True, "preview_sha256": digest(preview)}, preview
            return row, None
    except c2pa.C2paError as error:
        return {"embedded": False, "binding_ok": False, "trusted": False, "profiles": {},
                "error": type(error).__name__.removeprefix("_C2pa")}, None


def evaluate(rows, condition, field, require_trust):
    def eligible(row):
        return row["trusted"] if require_trust else row["binding_ok"]

    known = {}
    for name, label in LABELS.items():
        row = rows[condition]["PRE"][name]
        code = row["profiles"].get(field)
        if label != "original" and code and eligible(row):
            known.setdefault(code, []).append(label)
    expected = {"FB", "TL", "TW"}
    held_hits = false_triggers = 0
    predictions = {}
    for platform in PLATFORMS:
        predictions[platform] = {}
        for name, label in LABELS.items():
            row = rows[condition][platform][name]
            matched = known.get(row["profiles"].get(field), []) if eligible(row) else []
            prediction = matched[0] if len(matched) == 1 else None
            predictions[platform][name] = prediction
            held_hits += platform in expected and label != "original" and label == prediction
            false_triggers += label == "original" and prediction is not None
    distinct = len(known) == 2
    return {"distinct_calibration_profiles": distinct, "held_profile_hits": held_hits,
            "original_false_triggers": false_triggers, "predictions": predictions,
            "pass": distinct and held_hits == 6 and false_triggers == 0}


def batch(args):
    manifest = json.loads(read_frozen(ROOT / "social-reference-preset-inputs.json", SOURCE_SHA))
    assets = {(item["platform"], item["name"]): item for item in manifest["files"]}
    if len(manifest["files"]) != 12 or set(assets) != {(p, n) for p in PLATFORMS for n in LABELS}:
        raise ValueError("Unexpected frozen photo set")
    keys = sorted(assets, reverse=args.reverse)
    rows = {}
    previews = {}
    for mode, ctx in (("default", context()),
                      ("official", root_context(args.trust / "C2PA-TRUST-LIST.pem", OFFICIAL)),
                      ("interim", root_context(args.trust / "interim-anchors.pem", INTERIM,
                                               args.trust / "interim-store.cfg"))):
        with ctx:
            rows[mode] = {platform: {} for platform in PLATFORMS}
            for platform, name in keys:
                item = assets[platform, name]
                data = pinned_media(args.source / platform / name, item["bytes"], item["blob"])
                row, preview = inspect(data, ctx)
                rows[mode][platform][name] = row
                if preview is not None:
                    identity = (platform, name)
                    if identity in previews and previews[identity] != preview:
                        raise ValueError("Trust configuration changed linked preview")
                    previews[identity] = preview
    preview_checks = {}
    for platform, name in keys:
        if name == "original.jpg" or (platform, name) not in previews:
            continue
        pair = [assets[platform, edition] for edition in ("original.jpg", name)]
        original, edited = [pinned_media(args.source / platform / item["name"], item["bytes"], item["blob"])
                            for item in pair]
        check, _ = comparison(original, edited, previews[platform, name])
        preview_checks[f"{platform}/{name}"] = check

    controls = {}
    with context(False) as ctx:
        for name in ("adobe-20220124-CA.jpg", "adobe-20220124-E-dat-CA.jpg"):
            controls[name], _ = inspect(pinned_media(args.fixtures / name, *FIXTURES[name]), ctx)
    if not controls["adobe-20220124-CA.jpg"]["binding_ok"] or controls["adobe-20220124-E-dat-CA.jpg"]["binding_ok"]:
        raise ValueError("Positive or tampered control failed")
    summary = {}
    for mode, group in rows.items():
        cases = [row for platform in group.values() for row in platform.values()]
        summary[mode] = {
            "embedded": sum(row["embedded"] for row in cases),
            "binding_ok": sum(row["binding_ok"] for row in cases),
            "trusted": sum(row["trusted"] for row in cases),
            "linked_previews": sum(row.get("linked_preview", False) for row in cases),
            "approved_edited_previews": sum(
                check["matched"] and group[platform][name]["trusted"]
                for key, check in preview_checks.items() for platform, name in [key.split("/", 1)]
            ),
            "trusted_profiles": {field: evaluate(rows, mode, field, True) for field in ("full", "partial")},
        }
    technical = {field: evaluate(rows, "official", field, False) for field in ("full", "partial")}
    ready = (summary["official"]["approved_edited_previews"] == 8
             and any(result["pass"] for result in summary["official"]["trusted_profiles"].values()))
    return {"asset_manifest_sha256": SOURCE_SHA, "root_sha256": {"official": OFFICIAL, "interim": INTERIM,
                                                                 "interim_purposes": INTERIM_EKU},
            "sdk": c2pa.sdk_version(), "fixtures": controls, "rows": rows, "preview_checks": preview_checks,
            "summary": summary, "technical_profiles": technical, "eligible_for_replay_trial": ready}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("source", "trust", "fixtures", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    results = batch(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, sort_keys=True, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
