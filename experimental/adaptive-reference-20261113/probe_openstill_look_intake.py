"""Verify pinned OpenStill Originals and render auditable global look controls."""

from argparse import ArgumentParser
from hashlib import sha1, sha256
import json
from pathlib import Path
from time import monotonic
import zlib

import numpy as np
from scipy.ndimage import map_coordinates

from probe_reference_warmth_localization import GROS, ROOT as GROS_ROOT
from probe_target_mirror_chroma import STRENGTH, checked_json, checked_rgb, digest, json_to, panel, save
from run_positional_warmth_trial import read_manifest, read_photo
from spatial_render import finish_spatial

REVISION = "4df6f9ea60f7223ccaf4c4be04390fe0350e033c"
META = {
    "catalog.json": (239024, "174096eba0b5a10f6ae10932d1a17913a9747c35"),
    "originals.json": (20742, "78f2ed561f88aca0cc1f071eb8a973c6763afb1a"),
    "provenance.md": (69462, "d2a9aa124a2e137b9198da3e2a84cd992803d4be"),
    "cc0.txt": (7048, "0e259d42c996742e9e3cba14c677129b2c1b6311"),
}
ORIGINALS_START = 16632382
PACK_LENGTH = 18494456
PACK_BLOB = "62f9993c8daa7fcbc3795ed27e4306af9906bee5"
RANGE_SHA = "9b8106a49252da4ea1862f57103e82ea68ea9d63a052e7bb29fa9c6b29bfda00"
LUMA = np.array([.2126, .7152, .0722])
LOOKS = ("neutral", "warmer", "cooler", "lift-shadows", "gentle-s-curve", "warm-negative", "cool-slide")


def git_blob(data):
    return sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def read_tables(source):
    metadata, hashes = {}, {}
    for name, (length, expected) in META.items():
        data = (source/name).read_bytes()
        if len(data) != length or git_blob(data) != expected:
            raise ValueError(f"Unexpected published metadata: {name}")
        metadata[name] = data
        hashes[name] = dict(bytes=length, git_blob=expected, sha256=sha256(data).hexdigest())
    catalog = json.loads(metadata["catalog.json"])
    recipes = json.loads(metadata["originals.json"])["looks"]
    entries = [row for row in catalog["entries"] if row.get("creator") == "OpenStill" and row["id"].startswith("openstill-")]
    if len(entries) != 77 or {r["name"] for r in recipes} != {e["name"] for e in entries}:
        raise ValueError("The pack catalog and recipe scope do not match")
    published = metadata["provenance.md"].decode()
    data = (source/"library.bin").read_bytes()
    if len(data) == PACK_LENGTH:
        if git_blob(data) != PACK_BLOB or not data.startswith(b"OSLUTPK1"):
            raise ValueError("Full published pack has changed")
        data = data[ORIGINALS_START:]
    if len(data) != PACK_LENGTH - ORIGINALS_START or sha256(data).hexdigest() != RANGE_SHA:
        raise ValueError("Originals data range has changed")
    cursor = ORIGINALS_START
    tables, records = {}, {}
    for row in sorted(entries,key=lambda item:item["offset"]):
        label = row["id"]
        name = label.removeprefix("openstill-")
        dimension = row["dimension"]
        if (row["license"] != "CC0-1.0" or dimension != 33 or cursor != row["offset"] or
                f"| {label} | {row['name']} | CC0-1.0 | OpenStill | originals.json |" not in published):
            raise ValueError(f"Unverified Original catalog row {label}")
        end = cursor + row["length"]
        payload = zlib.decompress(data[cursor-ORIGINALS_START:end-ORIGINALS_START], wbits=-15)
        values = np.frombuffer(payload,dtype="<u2").cumsum(dtype=np.uint64).astype("<u2")
        if values.size != 3*dimension**3 or sha256(values.tobytes()).hexdigest()!=row["checksum"]:
            raise ValueError(f"Invalid decoded LUT {label}")
        cube = values.reshape(3, dimension, dimension, dimension).transpose(1,2,3,0)
        tables[name] = np.floor(cube.astype(np.float64)*1_000_000/65535+.5)/1_000_000
        records[name]=dict(byte_range=[cursor,end-1],category=row["category"],planes_sha256=row["checksum"])
        cursor=end
    if cursor != PACK_LENGTH:
        raise ValueError("Originals range has unclaimed bytes")
    return tables, records, hashes


def interpolate(table, rgb):
    position = rgb * (table.shape[0]-1)
    lo = position.astype(np.int32)
    hi = np.minimum(lo+1,table.shape[0]-1)
    fraction = position-lo
    rendered = np.zeros(rgb.shape, dtype=np.float64)
    for red in (0,1):
        for green in (0,1):
            for blue in (0,1):
                bits=(red,green,blue)
                ids=tuple((hi if bit else lo)[...,i] for i,bit in enumerate(bits))
                weight=np.prod([fraction[...,i] if bit else 1-fraction[...,i] for i,bit in enumerate(bits)], axis=0)
                rendered+=table[ids[2],ids[1],ids[0]]*weight[...,None]
    return rendered


def audit_palette(tables):
    grid=np.linspace(0,1,9)
    # Offset internal coordinates to verify interpolation instead of only lattice points.
    grid[1:-1]+=0.007
    grid=np.stack(np.meshgrid(grid,grid,grid,indexing="ij"),axis=-1).reshape(-1,3)
    responses={}
    max_error=0.
    for name,table in tables.items():
        color=interpolate(table,grid)
        reference = np.column_stack([map_coordinates(table[...,c],grid[:,::-1].T*(table.shape[0]-1),order=1,mode="nearest")
                                     for c in range(3)])
        max_error=max(max_error,float(np.abs(color-reference).max()))
        responses[name]=color*255
    if max_error>1e-12 or float(np.abs(responses["neutral"]-grid*255).max())>.003:
        raise ValueError("Failed independent table sampling or identity")
    names=list(responses)
    deltas=np.array([np.abs(responses[left]-responses[right]).mean() for i,left in enumerate(names) for right in names[i+1:]])
    return dict(samples=len(grid),comparisons=len(deltas),interpolation_max_error=max_error,
                near_pairs_at_1_rgb8=int(np.sum(deltas<=1)),distinct_table_count=len(set(sha256(t.tobytes()).hexdigest() for t in tables.values())),
                median_pair_mae_rgb8=float(np.median(deltas)))


def controls(base):
    manifest = read_manifest()
    photos = {}
    for family in ("mit", "beyond_rgb"):
        entries=manifest["families"][family]["reference"]
        for state in ("base","captured"):
            photos[family+"-"+state]=read_photo(base,entries[state],family),entries[state]["png_sha256"]
    root=base/GROS_ROOT
    registered=checked_json(root/"results.json",GROS)
    for lamp in ("cold","warm"):
        identity=registered["intake"]["2"][lamp]["hashes"]["off"]
        photos["gros-"+lamp]=checked_rgb(root/"2"/lamp/"off.png",identity),identity
    return photos


def apply_table(image, table):
    result=np.empty_like(image)
    for start in range(0,len(image),192):
        rows=slice(start,start+192)
        result[rows]=np.rint(interpolate(table,image[rows]/255.)*255).clip(0,255).astype(np.uint8)
    return finish_spatial(image,result,STRENGTH)


def metrics(original, rendered):
    delta=np.subtract(rendered,original,dtype=np.int16)
    y=original@LUMA
    shadow=y<=np.quantile(y,.25)
    high=y>=np.quantile(y,.75)
    shift=delta@LUMA
    return dict(mae=float(np.abs(delta).mean()),identity=not bool(delta.any()),
                red_minus_blue_median=float(np.median(delta[...,0]-delta[...,2])),
                shadow_luma_median=float(np.median(shift[shadow])),highlight_luma_median=float(np.median(shift[high])))


def run(base, source, out):
    began=monotonic()
    tables, decoded, metadata=read_tables(source)
    palette=audit_palette(tables)
    out.mkdir()
    rendered={}
    for label,(photo,identity) in controls(base).items():
        folder=out/label
        folder.mkdir()
        images={"input":photo}
        results={}
        for look in LOOKS:
            pixels=apply_table(photo,tables[look])
            output=save(folder/f"{look}.png",pixels)
            images[look]=pixels
            results[look]=dict(output=output,**metrics(photo,pixels))
        board=panel(folder/"comparison.png",{
            "reference":{name:images[name] for name in ("input","neutral","warmer","cooler")},
            "global looks":{name:images[name] for name in LOOKS[3:]}
        })
        rendered[label]=dict(input_sha256=identity,board=board,outputs=results)
    checks={"neutral":all(v["outputs"]["neutral"]["identity"] for v in rendered.values()),
            "warmer": all(v["outputs"]["warmer"]["red_minus_blue_median"]>0 for v in rendered.values()),
            "cooler": all(v["outputs"]["cooler"]["red_minus_blue_median"]<0 for v in rendered.values()),
            "lift_shadows":all(v["outputs"]["lift-shadows"]["shadow_luma_median"]>0 for v in rendered.values())}
    for look in ("warmer","cooler"):
        checks[look+"_both_scene_types"]=all(any(label.startswith(prefix) and v["outputs"][look]["mae"]>1
             for label,v in rendered.items()) for prefix in ("gros", "mit"))
    if monotonic()-began>180:
        raise TimeoutError("Exceeded the fixed intake budget")
    script=Path(__file__)
    json_to(out/"results.json",dict(revision=REVISION,full_remote_blob=PACK_BLOB,originals_range_sha256=RANGE_SHA,
            metadata=metadata,tables=decoded,palette_audit=palette,photos=rendered,checks=checks,strength=STRENGTH,
            source_sha256=digest(script),protocol_sha256=digest(script.with_name("openstill-look-supervision-intake-protocol.md"))))
    print(palette, checks, flush=True)
    print(f"Elapsed {monotonic()-began:.2f} seconds",flush=True)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("base","source","out"):
        parser.add_argument(name,type=Path)
    run(**vars(parser.parse_args()))
