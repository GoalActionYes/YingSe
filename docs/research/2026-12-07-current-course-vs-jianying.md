# 映色课程候选与剪映色彩克隆对照

同画面暖色还原中，映色更接近参考。两组跨场景人像中，参考暖调传入量相近时，剪映原生预览都更能保住肤色。

| 样片和指标 | 映色视频颜色一致试用版 `b3c93d1` | 剪映专业版 | 现场可看的差异 |
| --- | ---: | ---: | --- |
| 同画面色块，满强度与参考的平均误差 | 1.62 | 10.53 | 映色的灰阶和高光更接近参考。 [成片对照](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/chart/paired-comparison.png) |
| 跨场景人像一，双颊冷向变化 | 35.21 | 13.40 | 映色 100% 和剪映 80 档传入的暖调为 10.26／10.47，映色的脸和左侧浅背景仍更偏冷。 [同帧对照](../../outputs/adaptive-reference-20261113/jianying-portrait-strength-20261207-a/暖调与偏色对照.png) |
| 跨场景人像二，双颊冷向变化 | 14.89 | 9.02 | 映色 80% 和剪映 80 档传入的暖调为 9.38／10.15。两侧浅幕布在映色里偏暖，在剪映里偏冷。 [同帧对照](../../outputs/adaptive-reference-20261113/jianying-gros-second-target-20261207/comparison-final/compare.png) |

每组给两款软件同一目标和同一参考，在第 1 秒取画面。色块使用两款软件实际导出的 MP4，可逐像素比较，平均绝对差越小代表越接近参考。人像同时用「现场青光」和「同一张参考另外加暖」，看两款实际传入的暖调有多接近，再量青光引起的肤色偏移。人像数字用脸颊红减蓝的变化表示，表中单位均为 RGB8。第二组只测了映色的 0%、80%、100% 三档。 [色块成片测试](2026-12-07-jianying-course-paired.md) · [人像一逐档测量](2026-12-07-jianying-portrait-strength.md) · [人像二逐区测量](2026-12-07-jianying-gros-second-target.md)

色块使用剪映专业版 11.6.0.14552。两个真人对照使用剪映专业版 11.9.3.14954 的本地原生预览，调色导出在该环境提示需开通会员。两组人像是照片制成的静止短片，三组均已用于开发。结果适用于这些样片的画面比较。独立人像的自然度和视频运动稳定性仍待验证。

## 观看对照

- 真人测试的共同输入。先看原片肤色，再看两张参考如何改变冷暖。 [目标原片第 1 秒](../../outputs/adaptive-reference-20261113/jianying-native-cross-scene-20261207/target-sdr-t1.png) · [青光参考](../../outputs/adaptive-reference-20261113/jianying-native-cross-scene-20261207/reference-light-only.png) · [同一参考加暖](../../outputs/adaptive-reference-20261113/jianying-native-cross-scene-20261207/reference-light-and-warm-look.png)
- [色块满强度、半强度和关闭调色的成片对照](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/chart/paired-comparison.png)
- [真人同帧对照](../../outputs/adaptive-reference-20261113/jianying-portrait-strength-20261207-a/暖调与偏色对照.png) · [映色候选暖调成片](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/portrait/warm-100.mp4) · [映色候选青光成片](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/portrait/cyan-100.mp4)

课程可展示同画面颜色还原，也可用人像说明下一版遇到的问题。第一组把映色从 100% 降到 40%，脸颊冷向变化从 35.21 降到 14.46，已接近剪映的 13.40，但暖调只保留剪映的 41%。第二组两边幕布的冷暖变化方向相反，现有素材缺少期望幕布颜色，因此保留两款画面供判断。

后续候选可先用这组材料做开发回归。每例同时对照剪映和现版映色，固定输入、取帧位置和手动参数，在实际暖调接近时检查两颊、浅色区和整图。人像冷偏降低时，同时确认参考暖调仍有效，尤其要看背景没有一起失去风格。通过既有开发门槛后，再用未参与开发的素材比较自然度、风格一致性和浅色物的明显偏色，并对运动、遮挡和切镜完成视频验收。

## 浏览器播放口径复核

固定先前发布的 3 组开发素材、同一秒、同一测区、同一软件强度。按原对照的脸颊暖调响应差不超过 2 RGB8 判断力度是否相近。为模拟最新 MP4 试用版的格式变化，对已验证的映色成片只补写 sRGB 传递标记，校验全部解码 YUV、帧数和呈现时间保持。两款色卡实际成片和参考图均读入本机 Edge sRGB 画布。人像继续使用已有剪映原生预览，映色改用同帧的 Edge 播放取样。保留旧映色 MP4 的浏览器读数和此处的标记者，免于混用播放器设置。

| 固定场景 | 映色旧 MP4 | 映色补标记 | 剪映实际结果 |
| --- | ---: | ---: | ---: |
| 色块 100% 与参考均差 | 6.66 | 1.71 | 10.35 |
| 人像一两颊冷偏，映色 100% | 32.67 | 34.82 | 13.40 |
| 人像二两颊冷偏，映色 80% | 13.45 | 14.30 | 9.02 |

两幅人像补标记后的暖调响应为 9.93／8.79 RGB8，剪映是 10.47／10.15，均保持在原匹配范围。在人像二另存的 100% 档，暖调响应 10.77，冷偏 17.58，也不改变此组判断。对这三组开发图，颜色还原和肤色的原比较方向都保持。人像的剪映调色仍只有原生窗口预览。视频运动、独立素材和自然偏好不由此检查判定。 [记录和视频哈希](2026-12-07-jianying-display-comparison-evidence.json) · [复算脚本](../../experimental/adaptive-reference-20261113/check_jianying_display_comparison.py)

`check_jianying_display_comparison.py` 依次接收旧版复跑目录、剪映人工验证目录、研究输出目录、Edge 程序、本机 Playwright Core 入口和新输出目录，路径含空格时各自加引号。媒体及本机浏览器取样留本机。两次独立运行的公开回执相同。

## 视频颜色一致试用版复跑

在独立候选 b3c93d1 上启用视频颜色一致试用模式，保持同一输入、第 1 秒分析及取帧、默认手动参数，重新导出映色一侧。色块三档、人像一两参考各十一档、人像二两参考各三档。31 份 MP4 和 51 份 PNG 与前一候选逐字节一致，三个画面的对照结论保持。全程 186.48 秒，包括软件上传、分析、视频导出、抽帧及哈希核验。剪映一侧沿用核过身份的实际成片和原生预览。 [试用版与回退](https://github.com/GoalActionYes/YingSe/blob/b3c93d1a45ca74b45d9b8de7d2711a48569c135e/docs/COURSE_CONSISTENT_VIDEO_COLORS.md) · [本机复跑回执](../../outputs/adaptive-reference-20261113/jianying-course-consistent-video-colors-1796620845555239500/verification.json)

另从原有落盘帧直接复算色块参考误差、两组真人的双颊冷向和暖向。人像二也用更紧的复拍核对画框复算，剪映的冷向及暖向读数为 9.66／10.45，映色 80% 的读数仍为 14.89／9.38，暖调接近时映色更易染冷。两组人像使用同一对参考，验证的是目标人物变化时这一差异是否还能看到。下一候选可用这两组做开发对照，先匹配实际暖调，再看肤色、浅色背景、整图风格及高光退化。

复现时沿用下方的色块和人像一脚本，将工作树替换为 course-consistent-video-colors，两项课程版本设为 b3c93d1a45ca74b45d9b8de7d2711a48569c135e。在验证进程为 make_spatial_workbench 固定 consistent_video_colors=True，对应 16 号入口。人像二用其记录中的目标视频和两份参考，按 0%、80%、100% 导出并在第 1 秒抽帧。汇总回执 SHA-256 为 5add5bcf26fcc247dd3f105d21ec012c8edff98f58b49aa7fc533f249fe15898。 [最新色块成片对照](../../outputs/adaptive-reference-20261113/jianying-course-consistent-video-colors-1796620845555239500/chart/paired-comparison.png) · [人像一回执](../../outputs/adaptive-reference-20261113/jianying-course-consistent-video-colors-1796620845555239500/portrait/results.json) · [人像二输入与测区](2026-12-07-jianying-gros-second-target-inputs.json)

## 前一课程候选 ac6469f 复跑

使用候选 `ac6469f0d8b686759817fdfadee4974fb98077ac`，通过实际上传、分析及导出接口重新导出色块 3 份 MP4、真人 22 份 MP4。沿用同一原片、参考、分析时刻、默认微调与测区。170.2 秒包括应用处理、文件导出、抽帧和验证。25 份 MP4、45 份 PNG 均与 `ef94536` 对应结果逐字节一致。另从保存的实际画面复算 4 项色块误差和 6 项脸颊测量，结果一致。

- 同画面合成色块在 100% 时，映色与参考的 RGB8 平均绝对差为 1.62，剪映为 10.53。两边均使用实际 MP4 的第 1 秒。 [灰阶和高光并排图](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/chart/paired-comparison.png)
- 跨场景真人在暖调响应接近时（映色 10.26、剪映 10.47），青光参考在映色的人脸上引起 35.21 RGB8 冷向变化，剪映原生预览为 13.40。映色 40% 时冷向为 14.46、暖向为 4.25。剪映真人组沿用固定的原生 80 档预览。对照只覆盖这个目标镜头和两张参考。 [同一帧并排图](../../outputs/adaptive-reference-20261113/jianying-portrait-strength-20261207-a/暖调与偏色对照.png) · [映色青光成片](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/portrait/cyan-100.mp4) · [映色暖调成片](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/portrait/warm-100.mp4)

复跑时将下方命令的课程工作树换为 `course-linear-aligned-fallback`，并将两个脚本的课程版本变量设为本节完整提交号。两个回执的 SHA-256 分别为色块 `170507a4365531e5ef088328eaf5e5b83b9abe9995c89ac1667c82e482c612b1` 和真人 `706f5902f1713bee6366a013c23df22f210204778dae01f64d43405342e834e1`。 [色块回执](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/chart/evidence.json) · [真人回执](../../outputs/adaptive-reference-20261113/jianying-course-aligned-fallback-20261207/portrait/results.json)

## 前一课程候选复跑

当前独立候选 `ef945360b13f17ba465cf646a68210cfd7c93844` 使用同一组素材、分析时间、默认微调和强度，从实际软件接口重新导出 3 份色块 MP4 和 22 份真人 MP4。导出、抽帧与核验共 168.3 秒。25 份 MP4、45 份 PNG 均与 `358c0f9` 的对应文件逐字节一致。色块参考误差另从四张实际导出帧复算，人像的全部测区与强度判断与上一候选一致。

- **同画面暖色还原。** 映色的优势可以用灰阶和高光现场演示。满强度时，映色与参考的平均误差为 1.62 RGB8，剪映为 10.53。 [两款软件的实际成片帧并排图](../../outputs/adaptive-reference-20261113/jianying-course-linear-png-20261207/chart/paired-comparison.png)
- **跨场景真人肤色。** 剪映原生预览与映色成片的脸颊暖向响应分别为 10.47 和 10.26 RGB8，青光参考引起的冷向变化分别为 13.40 和 35.21。将映色调至 40% 时，冷向变化为 14.46，暖向响应降至 4.25。看并排图时，先看上排两颊和左侧浅背景，再看下排增加了多少暖色。 [真人同帧对照](../../outputs/adaptive-reference-20261113/jianying-portrait-strength-20261207-a/暖调与偏色对照.png) · [映色青光成片](../../outputs/adaptive-reference-20261113/jianying-course-linear-png-20261207/portrait/cyan-100.mp4) · [映色暖调成片](../../outputs/adaptive-reference-20261113/jianying-course-linear-png-20261207/portrait/warm-100.mp4)

答辩可概括为：“同画面风格还原这组里，映色的灰阶和高光更接近参考。换成另一场景的人像参考，剪映保住肤色的表现更好，这正是映色下一版要改的地方。”

复跑下方命令时将工作树改为 `course-linear-png`，将课程提交身份换为本节的完整提交号。色块回执 SHA-256 为 `1ae30b9d3cb98f2007abf11df9056df4d8d46fae9a56a28ef91c1dacef7938f5`，真人回执为 `7921f31d5539152f1ac978e134c6d41b1001b7e10059ac55013d3abc86943aba`。 [色块回执](../../outputs/adaptive-reference-20261113/jianying-course-linear-png-20261207/chart/evidence.json) · [真人回执](../../outputs/adaptive-reference-20261113/jianying-course-linear-png-20261207/portrait/results.json)

## 上一候选的完整复跑

课程候选 `358c0f9baf6b1d812c7b2406d2c71c36e253c2cb` 使用相同原素材、参考图、分析位置、测区和强度，经实际应用接口重新导出 3 份色块 MP4 和 22 份真人 MP4，用时 166.3 秒，包括导出、抽帧和文件核对。45 份对照 PNG 和 22 份真人 MP4 与上一候选逐字节一致，两组结果保持相同。剪映一侧使用已经留存并核对哈希的实际成片和原生预览。

[最新色块对照](../../outputs/adaptive-reference-20261113/jianying-course-webp-alpha-20261207/chart/paired-comparison.png) · [最新真人青光成片](../../outputs/adaptive-reference-20261113/jianying-course-webp-alpha-20261207/portrait/cyan-100.mp4) · [最新真人暖调成片](../../outputs/adaptive-reference-20261113/jianying-course-webp-alpha-20261207/portrait/warm-100.mp4)

沿用下方复跑命令时，将课程工作树换成 `course-webp-alpha` 下的项目，并将课程提交身份换为本节的完整提交号。两份本机回执的 SHA-256 为色块 `8325cb6e13675d874b5cb8ab374d958759e5f52fbe39fa4f9144083adb6607c1` 和真人 `53588c95c8a64fc2c563ff98e15e0c1c91a6366ffd9ed475a9ddee31123c6b19`。 [色块回执](../../outputs/adaptive-reference-20261113/jianying-course-webp-alpha-20261207/chart/evidence.json) · [真人回执](../../outputs/adaptive-reference-20261113/jianying-course-webp-alpha-20261207/portrait/results.json)

## 上一课程候选复跑

在课程候选 `fc8e9a195b1cd2b074721b7b290720b8cf6b6483` 中，保持原素材、分析位置、调色设置和测区，走实际应用接口重出 3 份色表 MP4 和 22 份真人 MP4。45 份 PNG 均与上一课程候选的对应文件逐字节一致，真人组的 22 份 MP4 也全部一致。表中胜负和肤色测量保持相同。这次验证确认了 PNG 色彩声明修复对这两组既有对照无影响。

[当前版色表对照](../../outputs/adaptive-reference-20261113/jianying-course-cicp-20261207/chart/paired-comparison.png) · [当前版色表回执](../../outputs/adaptive-reference-20261113/jianying-course-cicp-20261207/chart/evidence.json) · [当前版真人青光成片](../../outputs/adaptive-reference-20261113/jianying-course-cicp-20261207/portrait/cyan-100.mp4) · [当前版真人暖调成片](../../outputs/adaptive-reference-20261113/jianying-course-cicp-20261207/portrait/warm-100.mp4) · [当前版真人回执](../../outputs/adaptive-reference-20261113/jianying-course-cicp-20261207/portrait/results.json)

沿用下方命令时，将课程工作树换成 `course-png-cicp` 下的项目，将课程提交身份换成上面的完整提交号。两份本机回执的 SHA-256 依次为 `45a8226091ad074f70aee300b06853f7dea14c49bfcc9f868449e064e8b91088` 和 `a51a55d152a83255777754dcdbb65514be2ca944b8fef437a005c412faab84a2`。

## 版本和复跑记录

映色使用课程候选 `c50a7a88d266cc84f4afcad01506c173f6de5f56`。核对原生输入哈希后，经实际应用上传、分析及导出接口复跑。色块重新导出 3 份 MP4。真人两张参考各导出 11 档，共 22 份 MP4。两组的 45 份 PNG 与课程基线 `1f21f34` 对应文件逐字节一致，因此真人可继续使用既有并排图。复跑用时 169 秒，包括本地应用流程、导出、抽帧和数值核对。 [本机色块数值](../../outputs/adaptive-reference-20261113/jianying-current-course-paired-20261207/evidence.json) · [本机真人数值和成片哈希](../../outputs/adaptive-reference-20261113/jianying-current-course-portrait-20261207/results.json)

在研究工作树运行下列命令。需要候选工作树及本机留存的原生素材和预览。两项既有验证程序只在本次进程内改用候选提交身份，其他输入、设置和指标沿用原协议。

~~~powershell
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$env:YINGSE_JIANYING_FIXTURES = (Resolve-Path -LiteralPath 'outputs/剪映人工验证').Path
@"
from os import environ
from pathlib import Path
import sys
from time import time_ns

root = Path.cwd()
sys.path.insert(0, str(root / "experimental/adaptive-reference-20261113"))
import probe_jianying_course_paired as paired
import probe_jianying_portrait_strength as portrait

course = Path("C:/Users/HP/.codex/worktrees/course-irregular-alpha") / root.name
base = root / "outputs/adaptive-reference-20261113"
paired.COURSE = portrait.COURSE = "c50a7a88d266cc84f4afcad01506c173f6de5f56"
stamp = time_ns()
paired.run(course, Path(environ["YINGSE_JIANYING_FIXTURES"]), base / f"jianying-course-paired-repro-{stamp}", False)
portrait.run(
    base / "jianying-native-cross-scene-20261207",
    root / "docs/research/2026-12-07-jianying-cross-scene-preview-evidence.json",
    course,
    base / f"jianying-course-portrait-repro-{stamp}",
    False,
)
"@ | & '.tools/adaptive-env/Scripts/python.exe' -X utf8 -u -
~~~
