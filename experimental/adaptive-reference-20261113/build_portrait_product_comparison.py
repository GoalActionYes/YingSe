"""Build an offline view from the two frozen normal-workbench export archives."""

from argparse import ArgumentParser
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from shutil import copyfile

from PIL import Image


ARCHIVES = {
    "authored": ("portrait-white-balance-choice-a",
                 "96efebcc6fb0cdeda458d7e5bee4d8045f101da134d199ba1efdaf249b90b420",
                 "96f96872427f7c05d9f68e4519d08d794fbddfb2cc41ff7b406620e735983c25"),
    "lamp": ("warmth-development-workbench-b",
             "c8ca2e1a495337b5f93348d99e889548fa5731ddc29c3f517d042c4f7c830dea",
             "e085099d294e24e6b1acd4cec0d43248e2384b3703e593b386ddd0318dbf5aa0"),
}
BASELINES = {"stable": ("global", None),
             "13": ("grid", "4606d1ded313fab16be9b22d635c14e230044668fe730dbe66e55822c0950e9c")}
CODE = "c1d65198cfa49ea4655d4eceb03421f6cb6c688131576cee4ce9c36f77aa2ee1"
CASES = (
    ("01", "authored", "gros", "stable", "借整体轻暖色，留住脸和白幕的层次"),
    ("02", "lamp", "skin/3-from-2", "13", "参考只换了现场灯，观察脸和白幕是否被染偏"),
    ("03", "authored", "linus", "13", "换一个拍摄场景，检查轻暖色是否还能被看出来"),
    ("04", "lamp", "skin/4-from-3", "stable", "换灯同时伴随快门变化，检查肤色和环境是否仍协调"),
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked_json(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Archive identity changed: {path}")
    return json.loads(path.read_bytes())


def add_asset(src, expected, destination, size=None):
    if digest(src) != expected:
        raise ValueError(f"Image identity changed: {src}")
    with Image.open(src) as image:
        if image.format != "PNG" or image.mode != "RGB" or image.n_frames != 1:
            raise ValueError(f"Expected RGB PNG: {src}")
        if size is not None and image.size != size:
            raise ValueError(f"Output dimensions differ from target: {src}")
        if image.text:
            raise ValueError(f"Text metadata could reveal the version: {src}")
        image.load()
        size = image.size
    copyfile(src, destination)
    return dict(sha256=expected, size=list(size), file=destination.name)


def role_sources(base, archive, suite, case, role):
    if suite == "authored":
        source = archive / "inputs"
        return source / f"{case}.png", source / f"{role}.png"
    subject, donor = case.split("/")[1].split("-from-")
    lamp = role.split("-")[0]
    source = base / "gros-local-editor-channel-v2"
    return source / subject / "cold/off.png", source / donor / lamp / "off.png"


def board(base, out, archive, receipt, suite, case, alias, role, order):
    rows = [receipt[version]["outputs"][case][role] for version in order]
    targets = {receipt[version]["targets"][case] for version in order}
    if len(targets) != 1 or rows[0]["reference"] != rows[1]["reference"]:
        raise ValueError(f"Different inputs across versions: {case}/{role}")
    target, ref = role_sources(base, archive, suite, case, role)
    assets = {
        "target": add_asset(target, targets.pop(), out / f"{alias}-target.png"),
        "reference": add_asset(ref, rows[0]["reference"], out / f"{alias}-reference.png"),
    }
    shape = tuple(assets["target"]["size"])
    for label, version, row in zip(("a", "b"), order, rows):
        method, model = BASELINES[version]
        if row["analysis"] != dict(method=method, model=model, code=CODE):
            raise ValueError(f"Unexpected analysis identity: {case}/{role}/{version}")
        if row["shape"] != [shape[1], shape[0], 3]:
            raise ValueError(f"Unexpected output receipt dimensions: {case}/{role}/{version}")
        path = archive / version / "cases" / case / f"{role}.png"
        assets[label] = add_asset(path, row["output"], out / f"{alias}-{label}.png", shape)
    return assets


def figures(assets):
    labels = {"target": "目标原图", "reference": "参考图", "a": "成片 A", "b": "成片 B"}
    parts = []
    for role, text in labels.items():
        name = escape(assets[role]["file"])
        parts.append(f'<figure><figcaption>{text}</figcaption><a href="{name}">'
                     f'<img src="{name}" loading="lazy" alt="{text}，点击查看原尺寸"></a></figure>')
    return '<div class="comparison">' + "".join(parts) + '</div>'


HEADER = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>映色人像成片对照</title>
<style>
:root { color-scheme: dark; --text: #f0efec; --muted: #c5c3bc; --line: #41413f; }
* { box-sizing: border-box; }
body { margin: 0; padding: 2rem clamp(1rem, 4vw, 3rem); background: #20211f;
       color: var(--text); font: 1rem/1.6 system-ui, sans-serif; }
main { max-width: 78rem; margin: auto; }
header { max-width: 48rem; margin-bottom: 2rem; }
h1 { margin: 0; font-size: clamp(1.9rem, 4vw, 3rem); line-height: 1.2; }
h2 { margin: 0 0 .7rem; font-size: 1.35rem; }
p, li { color: var(--muted); }
nav { display: flex; flex-wrap: wrap; gap: .6rem 1.3rem; margin: 1rem 0; }
nav a { color: #dfcfa6; text-underline-offset: .3em; }
section { border-top: 1px solid var(--line); padding: 1.4rem 0 2rem; }
.comparison { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .65rem; }
figure { margin: 0; min-width: 0; }
figcaption { margin-bottom: .3rem; font-weight: 600; }
figure a { display: block; background: #171816; border: 1px solid var(--line); }
img { display: block; width: 100%; height: clamp(10rem, 24vw, 23rem); object-fit: contain; }
details { margin-top: 1rem; }
summary { color: #dfcfa6; cursor: pointer; }
details .comparison { margin-top: .7rem; }
@media(max-width: 850px) { .comparison { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
</head><body><main>
<header><h1>映色人像成片对照</h1>
<p>每组的两张成片分别由稳定版 1.3 和研究版 13 导出。两版使用相同参考、目标和 80% 强度，左右次序按组隐藏。点开图片可查看原尺寸。</p>
<p>先看想借什么风格，再判断暖色和明暗有没有传过来、人物和背景是否自然、哪里值得手调。看不出差别可以跳过。这是内部开发对照，页面不收集反馈。</p>
<nav aria-label="跳到案例"><a href="#case-01">作者轻暖色</a><a href="#case-02">实拍换灯</a>
<a href="#case-03">第二张暖调人像</a><a href="#case-04">换灯与快门</a></nav></header>
"""


def run(base, out):
    archives = {}
    receipts = {}
    for suite, (folder, export_hash, report_hash) in ARCHIVES.items():
        archive = base / folder
        archives[suite] = archive
        receipts[suite] = checked_json(archive / "exports.json", export_hash)
        report = checked_json(archive / "results.json", report_hash)
        recorded = report.get("output_receipt", report.get("exports"))
        if recorded != export_hash or (suite == "lamp" and report["strength"] != .8):
            raise ValueError(f"Historical receipt does not match its report: {suite}")

    out.mkdir()
    records, sections = [], []
    for alias, suite, name, first, title in CASES:
        roles = ("wall", "window") if suite == "authored" else ("warm-off", "cold-off")
        supporting = "只换参考的白平衡取样" if suite == "authored" else "只换参考的实拍灯档"
        order = (first, "13" if first == "stable" else "stable")
        primary, support = [board(base, out, archives[suite], receipts[suite], suite, name,
                                  alias + suffix, role, order)
                            for suffix, role in zip(("", "-support"), roles)]
        records.append(dict(alias=alias, suite=suite, case=name, roles=roles, order=order,
                            primary=primary, support=support))
        sections.append(f'<section id="case-{alias}"><h2>{escape(title)}</h2>{figures(primary)}'
                        f'<details><summary>{supporting}</summary>{figures(support)}</details></section>')
    page = out / "compare.html"
    page.write_text(HEADER + "".join(sections) + "</main></body></html>\n", encoding="utf-8")
    manifest = dict(scope="consumed development cases", strength=.8, archives=ARCHIVES, cases=records,
                    page_sha256=digest(page), human_evaluation_collected=False)
    (out / "private-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(records)} primary cases and {len(records)} supporting cases at {out}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
