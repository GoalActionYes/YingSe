"""Package two frozen reference-intent cases into a local page."""

from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROOF = ROOT / "docs/research/2026-12-04-canon-authored-cross-scene-evidence.json"
PROOF_SHA = "a061c5e2883060eecd13d1173cd06109b43bc0648d24d2a492e343f9cdcb4d65"
RENDERS = "canon-authored-cross-scene-20261204-a"


def digest(data):
    return sha256(data).hexdigest()


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Changed source: {path.name}")
    return data


def source_roles(base, proof):
    manifests = {}
    for key in ("gold_inputs", "repid_exports"):
        path, identity = proof["manifests"][key]
        manifests[key] = json.loads(checked(base / path, identity))

    gold = "pixls-creator-gold200-prepared-a/a"
    gold_photos = manifests["gold_inputs"]["photos"]
    repid = "repid-replay-c/inputs"
    repid_photos = manifests["repid_exports"]["input"]
    pairs = [
        ("gold-home", ("13", "known-pair"), {
            "target": (f"{gold}/home-off.png", gold_photos["home"]["pngs"]["a"]["off"]),
            "reference": (f"{gold}/statue-on.png", gold_photos["statue"]["pngs"]["a"]["on"]),
            "original": (f"{gold}/statue-off.png", gold_photos["statue"]["pngs"]["a"]["off"]),
        }),
        ("repid-1831", ("known-pair", "13"), {
            "target": (f"{repid}/1831-original.png", repid_photos["1831"]["original"]["png"]),
            "reference": (f"{repid}/0804-plus25.png", repid_photos["0804"]["plus25"]["png"]),
            "original": (f"{repid}/0804-original.png", repid_photos["0804"]["original"]["png"]),
        }),
    ]
    for number, (case, order, roles) in enumerate(pairs, start=1):
        hashes = proof["cases"][case]["authored"]["png_sha256"]
        roles.update({f"result{i}": (f"{RENDERS}/{case}-authored-{arm}.png", hashes[arm])
                      for i, arm in enumerate(order, start=1)})
        yield f"R{number}", order, roles


def build(base, output):
    proof_bytes = PROOF.read_bytes().replace(b"\r\n", b"\n")
    if digest(proof_bytes) != PROOF_SHA:
        raise ValueError("Changed authored comparison report")
    proof = json.loads(proof_bytes)
    if proof["strength"] != .8:
        raise ValueError("Expected 80% reference strength")
    review = []
    identity = {"schema_version": 1, "proof_sha256": PROOF_SHA, "cases": {}}
    for alias, order, roles in source_roles(base, proof):
        assets = {role: "data:image/png;base64," + b64encode(checked(base / filename, fingerprint)).decode("ascii")
                  for role, (filename, fingerprint) in roles.items()}
        review.append({"alias": alias, "assets": assets})
        identity["cases"][alias] = {"result_order": list(order), "image_sha256": {
            role: fingerprint for role, (_, fingerprint) in roles.items()}}
    manifest_bytes = (json.dumps(identity, sort_keys=True, indent=2) + "\n").encode("utf-8")
    payload = json.dumps({"material_sha256": digest(manifest_bytes), "cases": review}, separators=(",", ":"))
    template = Path(__file__).with_name("reference_intent_review.html").read_text(encoding="utf-8")
    if template.count("REVIEW_PAYLOAD") != 1:
        raise ValueError("Invalid review data placeholder")
    output.mkdir(parents=True)
    (output / "看图复核.html").write_text(template.replace("REVIEW_PAYLOAD", payload), encoding="utf-8", newline="\n")
    (output / "本机对照身份.json").write_bytes(manifest_bytes)
    print(f"2 cases, 10 verified images, material SHA-256 {digest(manifest_bytes)}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    build(**vars(parser.parse_args()))
