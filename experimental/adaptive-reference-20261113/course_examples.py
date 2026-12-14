"""Opt-in examples from the local handoff. Never select the grade by example ID."""
from pathlib import Path

from reference_color_app.server import public_media

APP = Path(__file__).resolve().parents[2]
BUNDLED = APP.name == "app" and APP.parent.name == "运行依赖"
ROOT = (APP.parent.parent if BUNDLED else APP / "outputs/2026-12-13-映色最终课程版") / "02-演示输入"
GALLERY = ROOT.parent / "04-全部对照/原尺寸"
# Only original and reference files are allowed as analysis inputs.
PHOTO_PAIRS = {
    "piano": ("T18", "夜曲"), "surf": ("T25", "潮汐"), "street": ("T16", "街影"),
    "parrots": ("T11", "赛场与鹦鹉"), "flowers": ("T04", "山谷与窗花"),
}
SHOWCASE = ROOT.parent / "实拍展映" if BUNDLED else APP / "outputs/映色实拍展映"
EXAMPLES = {
    "dusk": ("06-原比例切镜", "scene-cuts.mp4", "R03.png"),
    "sunset": ("05-跨镜头切换", "shot-change.mp4", "R03.png"),
    "beach": ("07-海滩", "T13.png", "R05.png"),
    "harbor": ("01-码头帆船", "T08.png", "R03.png"),
    "person": ("02-人像找帧", "target.mp4", "reference.png"),
    "failure": ("03-原色反例", "U18.png", "U18.png"),
    "movie": ("04-电影片段", "scene.mp4", "reference.png"),
}


def inputs(kind):
    if isinstance(kind, str) and kind in PHOTO_PAIRS:
        key, title = PHOTO_PAIRS[kind]
        return title, GALLERY/key/"original.png", GALLERY/key/"reference.png"
    if not isinstance(kind, str) or kind not in EXAMPLES:
        raise ValueError("演示组合无效。")
    folder, a, c = EXAMPLES[kind]
    directory = ROOT / folder
    target = directory / "原片" / a
    reference = directory / "参考" / c
    return folder[3:], target, reference


def load(store, kind):
    title, target, reference = inputs(kind)
    if not target.is_file() or not reference.is_file():
        raise ValueError("本机未找到课程示例，请检查交付包的演示输入，或直接选择自己的素材。")
    return dict(target=public_media(store.add_media(target, title+" · 原片"+target.suffix)),
                reference=public_media(store.add_media(reference, title+" · 参考"+reference.suffix)))
