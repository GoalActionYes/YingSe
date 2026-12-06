# 映色课程候选与剪映色彩克隆对照

同画面暖色还原中，映色更接近参考。面对另一场景的青光人像参考，剪映预览在保住肤色上表现更好。

| 样片 | 比较条件 | 实测结果 |
| --- | --- | --- |
| 同画面合成色块 | 剪映专业版 11.6.0.14552 与映色均使用实际 MP4，取第 1 秒 | 满强度时，映色与暖色参考的平均绝对差为 1.62 RGB8，剪映为 10.53。50% 时分别为 6.48 和 10.53。映色的灰阶和高光更接近参考。 |
| 跨场景真人 | 同一目标、同一对参考。剪映专业版 11.9.3.14954 的 80 档原生预览与映色成片比较 | 双颊暖调响应相近时，映色 100% 的青光冷向变化为 35.21 RGB8，剪映为 13.40。映色降至 40% 后，冷向变化接近剪映，暖调响应只剩剪映的 41%。 |

色块与同画面的参考可做逐像素比较，平均差越小代表还原越接近。真人组的参考来自另一场景。测试先用同一张参考加暖前后的脸颊红蓝差对齐暖调，再检查只用青光参考时的肤色变化。剪映调色成片导出需要会员，真人组沿用留存的原生预览。两组均为已使用过的开发素材，跨场景总体画质与视频运动稳定性仍需独立验证。 [色块成片测试与限制](2026-12-07-jianying-course-paired.md) · [真人测区与预览限制](2026-12-07-jianying-portrait-strength.md)

## 观看对照

- [色块满强度、半强度和关闭调色的成片对照](../../outputs/adaptive-reference-20261113/jianying-current-course-paired-20261207/paired-comparison.png)
- [真人同帧对照](../../outputs/adaptive-reference-20261113/jianying-portrait-strength-20261207-a/暖调与偏色对照.png) · [映色候选暖调成片](../../outputs/adaptive-reference-20261113/jianying-current-course-portrait-20261207/warm-100.mp4) · [映色候选青光成片](../../outputs/adaptive-reference-20261113/jianying-current-course-portrait-20261207/cyan-100.mp4)

课程可展示同画面颜色还原。下一版的跨场景测试要同时回答两个问题。参考里的暖调能否传过来？肤色和浅色背景能否少受参考现场灯色影响？总强度滑杆无法在本例中兼顾两点。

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
