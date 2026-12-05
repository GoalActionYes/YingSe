"""Audit the scope of embedded edits on a fixed group of public Lightroom exports."""

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.request import urlopen

import c2pa
from PIL import Image

from probe_reference_signed_parent import FIXTURES, context, digest
from probe_social_signed_edit_profile import OFFICIAL, inspect, linked_preview, pinned_media, root_context


SITE = "https://www.tbray.org/ongoing/When/202x"
SOURCES = {
    "lane.jpg": ("2024/10/29", 581843, "1f4352bf5dbbb44d0d6028686596ebf95f0f8aa328dd9da4327d48cd5c000df9"),
    "TXT55648.jpg": ("2025/06/17", 315746, "ad98aa10ecda53837732ac4a38097825fd7d72bc6de9fd0fccfc8e361851ad7e"),
    "TXT55638.jpg": ("2025/09/18", 653245, "2fc0b6f3f72add1aff5b84dcb7203969832f185f7c2ac6061a10604d259356e0"),
    "TXT55638-good.jpg": ("2025/09/18", 695645, "25a8dcb7d10e7787aaf51a3e60ccf75181f9eeec1782f986c56aab92deb27284"),
}
ACTIONS = {"c2pa.opened", "c2pa.created", "c2pa.color_adjustments", "c2pa.adjustedColor",
           "c2pa.cropped", "c2pa.edited", "c2pa.filtered", "c2pa.drawing", "c2pa.rotated"}
COLOR = {"c2pa.color_adjustments", "c2pa.adjustedColor", "c2pa.filtered"}
BASIC_TONE = {"Exposure", "Contrast", "Highlights", "Shadows", "Whites", "Blacks"}
CANDIDATE_CONTROLS = BASIC_TONE | {f"{name}2012" for name in BASIC_TONE} | {
    "Temperature", "Tint", "Saturation", "Vibrance", "Clarity", "Dehaze",
}
CONTROLS = CANDIDATE_CONTROLS | {"Texture", "Sharpness", "Crop"}
SCOPE = re.compile(r"mask|gradient|select.?sky|select.?subject|local|brush|radial|luminance.?range", re.I)
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def author_bytes(source, name, fetch):
    date, size, expected_hash = SOURCES[name]
    path = source / name
    url = f"{SITE}/{date}/-big/{name}"
    if fetch and not path.exists():
        with urlopen(url, timeout=15) as remote:
            payload = remote.read(size + 1)
    else:
        payload = path.read_bytes()
    if len(payload) != size or digest(payload) != expected_hash:
        raise ValueError(f"Published file changed for {name}")
    if fetch and not path.exists():
        path.write_bytes(payload)
    return url, payload


def edit_scope(payload, ctx):
    with BytesIO(payload) as source, c2pa.Reader("image/jpeg", source, context=ctx) as reader:
        report = json.loads(reader.json())
        active = report["manifests"][report["active_manifest"]]
        lists = [claim["data"].get("actions", []) for claim in active.get("assertions", [])
                 if claim["label"] in {"c2pa.actions", "c2pa.actions.v2"}]
        events = lists[0] if len(lists) == 1 else []
        preview = None
        if events:
            parameters = events[0].get("parameters", {})
            references = list(parameters.get("ingredients", []))
            if "ingredient" in parameters:
                references.append(parameters["ingredient"])
            opened = {**events[0], "parameters": {**parameters, "ingredients": references}}
            preview_id = linked_preview(active, [opened])
            if preview_id:
                with BytesIO() as image:
                    reader.resource_to_stream(preview_id, image)
                    preview = image.getvalue()
    operations = []
    for event in events:
        action = event["action"]
        parameters = event.get("parameters", {})
        field = parameters.get("com.adobe.acr")
        tool = parameters.get("com.adobe.tool")
        value = parameters.get("com.adobe.acr.value")
        fields_and_tools = " ".join(token for token in (field, tool) if isinstance(token, str))
        explicitly_global = isinstance(tool, str) and tool.casefold() in {"global", "whole image"}
        local = bool(SCOPE.search(fields_and_tools))
        control = field if isinstance(field, str) and field in CONTROLS else None
        numeric = bool(NUMBER.fullmatch(str(value)))
        operations.append({"action": action if action in ACTIONS else "other", "control": control,
                           "numeric_value_recorded": numeric, "local_label": local,
                           "global_label": explicitly_global and not local})
    colors = [row for row in operations if row["action"] in COLOR]
    supported_actions = COLOR | {"c2pa.opened"}
    replay_scope = bool(colors) and all(row["action"] in supported_actions for row in operations)
    replay_scope = replay_scope and all(
        row["global_label"] and row["control"] in CANDIDATE_CONTROLS and row["numeric_value_recorded"]
        for row in colors
    )
    return {"operations": operations, "global_scope_gate": replay_scope,
            "local_label_count": sum(row["local_label"] for row in operations), "color_actions": len(colors)}, preview


def dimensions(payload):
    with Image.open(BytesIO(payload)) as image:
        return list(image.size)


def audit(args):
    assets = {}
    for name in sorted(SOURCES, reverse=args.reverse):
        url, payload = author_bytes(args.source, name, args.fetch)
        assets[name] = {"url": url, "bytes": len(payload), "sha256": digest(payload),
                        "dimensions": dimensions(payload)}
        for key, ctx in (("official", root_context(args.trust, OFFICIAL)), ("diagnostic", context(False))):
            with ctx:
                row, _ = inspect(payload, ctx)
                evidence = {name: row.get(name) for name in ("embedded", "binding_ok", "trusted", "state",
                                                            "failures", "error")}
                preview = None
                if row["binding_ok"]:
                    scope, preview = edit_scope(payload, ctx)
                    evidence.update(scope)
            evidence["linked_preview"] = bool(preview)
            evidence["preview_dimensions"] = dimensions(preview) if preview else None
            evidence["preview_sha256"] = digest(preview) if preview else None
            evidence["passes_admission"] = bool(key == "official" and evidence["trusted"] and preview
                                                and evidence.get("global_scope_gate"))
            assets[name][key] = evidence
    fixtures = {}
    for name in ("adobe-20220124-CA.jpg", "adobe-20220124-E-dat-CA.jpg"):
        payload = pinned_media(args.fixtures / name, *FIXTURES[name])
        with context(False) as ctx:
            row, _ = inspect(payload, ctx)
        fixtures[name] = {"binding_ok": row["binding_ok"], "failures": row.get("failures", [])}
    if [row["binding_ok"] for row in fixtures.values()] != [True, False]:
        raise ValueError("Published normal and tampered controls must have distinct binding outcomes")
    return {"files": assets, "fixtures": fixtures, "sdk": c2pa.sdk_version(), "official_sha256": OFFICIAL}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("source", "trust", "fixtures", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        args.source.mkdir(parents=True, exist_ok=True)
    report = audit(args)
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
