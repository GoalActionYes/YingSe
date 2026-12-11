"""Verify the two existing course versions on photo operations, in fresh local sessions."""

from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from time import monotonic, sleep

import numpy as np
from PIL import Image
import torch

from probe_gros_local_editor_channel import actual_png, request, serving
from probe_local_tint_postprocess import digest, rgb
from probe_warmth_development_workbench import research13
from reference_color_app.server import make_server

SETTINGS = {"basic": {"temperature": 12., "brightness": 5.}}


def decode(data):
    with Image.open(BytesIO(data)) as image:
        return np.array(image.convert("RGB"))


def inline_png(uri):
    return decode(b64decode(uri.split(",",1)[1]))


def exports(server, mapping_id, media_id, strength, adjustments):
    job = request(server, "/api/export", dict(mapping_id=mapping_id,
                                               media_id=media_id, strength=strength,
                                               kind="png", adjustments=adjustments))
    deadline = monotonic() + 60
    while job["status"] in ("queued", "running"):
        if monotonic() > deadline:
            raise TimeoutError("Photo export did not complete")
        sleep(.05)
        job = request(server,"/api/jobs/"+job["id"])
    if job["status"] != "done":
        raise RuntimeError(job["status"])
    return request(server,job["result_url"])


def verify(factory, source, reference, dest):
    start = monotonic()
    dest.mkdir()
    with serving(factory(dest/"session")) as server:
        health = request(server, "/api/health")

        def upload(path):
            return request(server, "/api/media", path.read_bytes(), "image.png")["id"]

        target_id,reference_id = upload(source),upload(reference)
        mapping_id = request(server, "/api/analyze", {"target_id":target_id,"reference_id":reference_id})["mapping_id"]

        def preview(strength, settings=None):
            data = {"mapping_id":mapping_id,"strength":strength}
            if settings is not None:
                data["adjustments"] = settings
            reply = request(server,"/api/preview",data)
            return inline_png(reply["before"]),inline_png(reply["after"])

        original, zero = preview(0)
        np.testing.assert_array_equal(original, zero)
        _, zero_manual = preview(0,SETTINGS)
        assert not np.array_equal(zero_manual, zero)
        _, before = preview(.8)
        _, manual = preview(.8,SETTINGS)
        assert not np.array_equal(manual,before)
        assert not np.array_equal(before,original)
        restored = request(server, "/api/preview", {"mapping_id":mapping_id,"strength":.8})
        np.testing.assert_array_equal(inline_png(restored["after"]), before)
        target = rgb(source)
        restored_full,identity_hash = actual_png(server,target_id,target_id,dest/"identity.png")
        np.testing.assert_array_equal(restored_full,target)

        result = {}
        for name, adjust in (("original-controls",None),("manual",SETTINGS)):
            file = exports(server,mapping_id,target_id,.8,adjust)
            (dest/f"{name}.png").write_bytes(file)
            pixels = decode(file)
            assert pixels.shape == target.shape
            assert not np.array_equal(pixels,target)
            result[name] = sha256(file).hexdigest()
        assert result["original-controls"] != result["manual"]
        return {"app":health["app"],"variant":health.get("variant"),
                "checkpoint_sha256":getattr(getattr(server.store,"engine",None),"checkpoint_sha",None),
                "photo_shape":list(target.shape),"preview_shape":list(original.shape),
                "identity_sha256":identity_hash, "exports":result,
                "check_preview_changed":True,"check_zero_strength":True,"check_manual_at_zero":True,
                "check_manual_preview_and_export":True,"check_restore_original_controls":True,
                "seconds":round(monotonic()-start,3)}


def run(trial, out):
    out.mkdir()
    names = json.loads((trial/"inputs.json").read_text(encoding="utf8"))["prepared"]
    for path in ("target.png","reference-warm.png"):
        assert digest(trial/path) == names[path]
    report = {name:verify(factory,trial/"target.png",trial/"reference-warm.png",out/name)
              for name,factory in (("stable",make_server),("13",research13))}
    print(json.dumps(report,ensure_ascii=False,indent=2))
    (out/"photo-smoke-summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    torch.set_num_threads(4)
    run(*(Path(v) for v in sys.argv[1:]))
