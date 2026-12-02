# 两组成片可以同位测色，四个发布编号只算一个场景

2026-12-03。按 [事前协议](../../experimental/adaptive-reference-20261113/mediastorm-graded-frame-alignment-protocol.md) 核对影视飓风 CameraLogBench 发布的两组中间帧。各自的 Log 原片和发布成片在 1920×1080 上通过同位检查。交叉对照又发现两个原片编号拍摄的是同一处布景。四个编号只能作为一个开发场景组。这次核查没有运行映色或修改软件。

## 同位核对

| 原片 → 发布成片 | 作者标签 | 仿射内点，原位差不超过 1 像素的比例 | 最大四角位移 | 五个核查窗中最大位移 |
| --- | --- | --- | --- | --- |
| R025 → R024 | `rec709` | 980，100% | 0.132 像素 | 0.0172 像素以内 |
| R161 → R283 | `look` | 953，100% | 0.130 像素以内 | 0.0104 像素以内 |

两个保持几何的单调调色控制通过，两个 4 像素人为平移和两个交叉错配均被拒绝。上表是固定帧和测量点上的几何准入。颜色比较前仍需处理 LogC4／AWG4 与 Rec.709 的编码差异。原始 Log 和显示图的 RGB 差不能直接当作创意调色量。[固定发布和作者说明](https://huggingface.co/datasets/mediatech-tech/MediaStormBench/tree/234a74607d82869c740eec0021584da5f4963eba/CameraLogBench)

## 来源分组与下一步

直接查看四张帧，树、影子和建筑立面接缝均可对应。交叉错配虽然无法原位比色，仍各有 489 和 490 个仿射内点。五个窗口估计的位移幅度在 68.25–70.31 像素间。另在两张未调色原片上用水平梯度模板直接匹配四处，平移为向左 18–19 像素、向下 66–67 像素，匹配相关系数 0.8501–0.9799。现有证据将 R025、R024、R161、R283 归为一个内容组。两个 Log 编号是否取自同一条连续拍摄，发布记录未给出。

两个成片可作为一个无人场景的技术显示和风格端点开发对照。目前没有提供同一输入下的技术版与风格版，也没有不同场景采用同一创意配方的证明。厂商转换经过独立核对之前，不能把两个显示版的差归因于创意调色。按发布编号拆分这四张帧会把同一布景分到不同集合。以后纳入其它 CameraLogBench 条目时，先用内容相似性和几何重叠复核分组。当前两组都已消费。PST50 的封存规则照旧。

这组素材不含人脸，也没有不同场景在同一明确风格要求下的目标成片。本轮到此结束此发布的准入检查。继续推进普通两图画质，需要优先取得能同时观察人物、浅色区和有意调色的异场景对照，或者在已有受控人像中先验证新的可观测线索。无需用这四张帧安排训练。1.3 仍用于课程交付，独立画质、人评与完整视频目标仍未达到。

## 复现

四张 `p50.webp` 共 9,080,742 字节，逐件匹配发布 LFS SHA-256。按 CC BY-NC 4.0 用于本机课程研究，媒体、并排图和回执仅在本机。两遍运行分别约 13.8 秒及 14.0 秒，报告 SHA-256 均为 `62f8d94351ff6defbd8884fcd6c56ea0b6a8f4ff96dc108775147b0737fa3e6f`。PowerShell 独立核对两个真实配对和六个控制的准入结果。没有下载其它抽帧、源视频或训练材料。[许可](https://huggingface.co/datasets/mediatech-tech/MediaStormBench/blob/234a74607d82869c740eec0021584da5f4963eba/CameraLogBench/LICENSE)

按固定发布路径 `CameraLogBench/frames/real/<编号>/p50.webp` 取得四帧，按 `<编号>-p50.webp` 保存到下方本机目录。脚本内包含身份校验，目录 CSV 沿用 [发布目录核对](2026-12-03-pst50-mediastorm-catalogue.md)。使用本机 Python 环境中的 OpenCV 4.11、NumPy、Pillow。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$catalogue = "$base/pst50-mediastorm-source-20261203-a/ground_truth.csv"
$frames = "$base/mediastorm-graded-frame-p50-20261203-a"
$env:PYTHONPATH = '.tools/tf-convert-env/Lib/site-packages'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/audit_mediastorm_graded_frame_alignment.py $catalogue $frames "$frames/report-check.json"
~~~
