"""Verify the research output and exercise JPEG decode and the manual zero path."""
from argparse import ArgumentParser
from pathlib import Path
import json

import numpy as np
from PIL import Image, PngImagePlugin
import torch

from probe_gros_local_editor_channel import request, serving
from probe_portrait_manual_reach import export
from probe_portrait_monochrome_endpoint import LUMA, MANUAL, neutral
from probe_target_mirror_chroma import STRENGTH, digest, json_to
from probe_warmth_development_workbench import read_export, research13
from reference_color_app.adjustments import transform


JPEG_SHA = "efeb9b660bd121c86b574b68a853b1dabf6cbf7a12f46025e0a19d794f9e4d93"


def recorded_files(directory):
    return {path.relative_to(directory): digest(path) for path in directory.rglob("*")
            if path.is_file() and path.relative_to(directory).parts[0] != "session"}


def recheck_frames(original, second, metadata):
    if recorded_files(original) != recorded_files(second):
        raise ValueError("Two renders differed")
    measured = {}
    for case, row in metadata["results"].items():
        path = original / case
        with Image.open(path / "target.png") as picture:
            target = np.array(picture)

        def read(role, mode, identity):
            return read_export(path / f"{role}-{mode}.png", identity, target.shape)

        base = read("full", "13", row["baseline"]["full"])
        full = read("full", "candidate", row["candidate"]["full"])
        normal = read("standard", "candidate", row["candidate"]["standard"])
        zero = read("zero", "candidate", row["candidate"]["zero"])
        np.testing.assert_array_equal(zero, target)
        differences = (np.max(full, axis=2) - np.min(full, axis=2))
        assert np.count_nonzero(differences) == 0
        np.testing.assert_allclose(np.max(np.abs((full.astype(float)-base) @ LUMA)),
                                   row["max_brightness_error"], atol=1e-10)
        span = np.max(normal, axis=-1).astype(float) - np.min(normal, axis=-1)
        span_expected = (np.max(target, axis=-1).astype(float) - np.min(target, axis=-1)) * (1-STRENGTH)
        np.testing.assert_allclose(np.abs(span-span_expected).max(), row["max_80_percent_span_error"])
        measured[case] = dict(old_nongray_pixels=int(np.count_nonzero(np.ptp(base, axis=2))),
                              full_pixels=full.shape[0] * full.shape[1])
    return measured


def recheck_workbench(base, first, out, metadata):
    photo = first / "gros/target.png"
    jpeg = base / "portrait-published-edits-source/linus-second.jpg"
    if digest(photo) != metadata["target"]["gros"] or digest(jpeg) != JPEG_SHA:
        raise ValueError("Verification source changed")
    out.mkdir()
    tagged = out / "duplicate.png"
    info = PngImagePlugin.PngInfo()
    info.add_text("study", "different bytes, same RGB")
    with Image.open(photo) as source:
        target = np.array(source)
        source.save(tagged, pnginfo=info)
    assert digest(tagged) != digest(photo)
    torch.set_num_threads(4)
    with serving(research13(out / "session")) as server:
        def upload(path):
            return request(server, "/api/media", path.read_bytes(), path.name)["id"]

        target_id, duplicate_id, reference_id = map(upload, (photo, tagged, jpeg))
        assert target_id != duplicate_id
        reference, info = server.store.decode(server.store.get_media(reference_id))
        ref_shape = (2200,1866,3)
        normalized = read_export(first/"gros/gray.png",metadata["hashes"]["gros"]["gray"],ref_shape)
        np.testing.assert_array_equal(reference, normalized)
        assert neutral(reference)
        jpeg_map = request(server, "/api/analyze", dict(target_id=target_id, reference_id=reference_id))["mapping_id"]
        fine, fine_sha = export(server, target_id, jpeg_map, out/"jpeg-unchanged-13.png",1.,target.shape)
        known = read_export(first/"gros/full-13.png",metadata["results"]["gros"]["baseline"]["full"],target.shape)
        np.testing.assert_array_equal(fine,known)

        duplicate = request(server,"/api/analyze",dict(target_id=target_id,reference_id=duplicate_id))["mapping_id"]
        equal, equal_sha = export(server,target_id,duplicate,out/"duplicate-13.png",STRENGTH,target.shape)
        np.testing.assert_array_equal(equal,target)
        manual_target = np.rint(transform(target.astype(np.float32)/255,MANUAL)*255).astype(np.uint8)
        results = {}
        for name, mapping, strength in (("jpeg-zero-manual",jpeg_map,0.),("duplicate-manual",duplicate,STRENGTH)):
            actual, checksum = export(server,target_id,mapping,out / f"{name}.png",strength,target.shape,MANUAL)
            np.testing.assert_array_equal(actual,manual_target)
            results[name] = checksum
    candidate = read_export(first/"gros/manual-candidate.png",metadata["results"]["gros"]["manual_candidate"],target.shape)
    wrong = np.rint((candidate@LUMA)).astype(np.uint8)[...,None]
    order_difference = int(np.count_nonzero(np.any(candidate != wrong, axis=-1)))
    if not order_difference:
        raise ValueError("Manual fixture does not distinguish the application order")
    return dict(reference=JPEG_SHA, reference_color_preparation=info["spatial_color_preparation"],
                baseline=fine_sha, same_decoded_pixels=equal_sha, manual_unchanged_path=results,
                differing_pixels_for_incorrect_post_manual_projection=order_difference)


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("base","first","second","out"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    result_file=args.first/"results.json"
    metadata=json.loads(result_file.read_bytes())
    counts=recheck_frames(args.first,args.second,metadata)
    extra=recheck_workbench(args.base,args.first,args.out,metadata)
    json_to(args.out/"results.json",dict(main=digest(result_file),files=len(recorded_files(args.first)),
                                         counts=counts,normal_entry=extra,script=digest(Path(__file__))))
    print(len(recorded_files(args.first)),"matching artifacts")
