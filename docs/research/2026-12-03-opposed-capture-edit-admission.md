# 哪些实拍灯光对照可以用于训练

现有三组人像与两组室内 RAW 已经补齐冷、暖、关闭的成片。用原准入条件检查 13 处登记区域的正反换灯和冷暖编辑，一共 52 项。**本批没有一项同时达到方向、幅度和有效像素门槛，也没有新增逐像素监督材料。** 此前的 MIT 左墙和 Gros 白幕匹配仍能复验。本次结果用于决定采集什么数据和避免怎样的训练捷径。 [事前条件](../../experimental/adaptive-reference-20261113/opposed-capture-edit-admission-protocol.md) · [原训练准入](2026-11-24-spatial-condition-design.md)

## 真实灯光和编辑差在哪里

两种变化都以 RGB8 计。方向余弦至少 0.90，编辑幅度为拍摄变化的 75%–125%，可用像素覆盖至少 80%，两向量的平均绝对通道变化至少 3。MIT 复印室通过跨灯配准，客厅和三组人像只比较同部位的稳健颜色统计，保留与逐像素结果的区别。脸颊选用各灯档自己的登记框。 [人像灯光及显影](2026-12-03-gros-capture-opposed-grades.md) · [室内 RAW 灯位及显影](2026-12-03-mit-raw-crossed-opposed.md)

| 例子 | 实拍变化向量 | 有意编辑向量 | 方向余弦 | 编辑／拍摄幅度 |
| --- | --- | --- | ---: | ---: |
| 第 2 包左脸颊，暖灯到冷灯与 Cool | [−18, 9, 16] | [−4, 2, 4] | 0.998 | 23.3% |
| 第 2 包白幕，冷灯到暖灯与 Warm | [12, −1, −9] | [5, 0, −5] | 0.988 | 47.0% |
| MIT 复印室左墙，灯位 0 到 4 与 Cool | [−10, 8, 23] | [−4, 0, 5] | 0.920 | 24.3% |
| MIT 客厅左墙，灯位 4 到 0 与 Cool | [1.5, 4, 7] | [−6, 1, 5] | 0.465 | 96.0% |

三组人像 36 项中，12 项方向过线，幅度过线 0 项。室内 16 项中，4 项幅度过线，方向过线 1 项，同一行未同时满足。此前 OpenStill 的 MIT 左墙和 Gros 白幕分别复现旧表选择与通过状态，Beyond RGB 未通过也一致。这支持继续把现有强光样本放进回归，而把近似的实拍和后期变化单独采样。 [正控原始成片](2026-11-30-global-warm-light-look-overlap.md) · [复核摘要](2026-12-03-opposed-capture-edit-admission-evidence.json)

## 下一批先取怎样的照片

1. **优先补两组独立的人像来源。** 每组固定相机、三脚架、快门、光圈、ISO 和白平衡。主体保持姿态并复拍同档，白色材料同时入镜。保留 RAW、灯位记录、两档实拍原图，以及每档分别施加同一份固定编辑的成片。
2. **先预检小量换灯。** 用第 2 包左脸颊的 Cool 为例，方向仍相近时，当前实拍变化的约 19%–31% 才能和原编辑幅度相配。复印室左墙例约为 19%–32%。这两个区间是归一化的显示域 RGB 变化，只用来判断试拍结果。将灯具设置固定在可复现的两个邻近档位，再实际测量和筛选。若方向接近客厅例的 0.465，应换相对光色或布光，单独调强度不能提高余弦。
3. **先让一个测区通过全套准入，再扩大取样。** 目标前三帧固定为 A 灯、B 灯、再拍 A 灯。前后 A 用于测姿态和灯光漂移。通过原配准、像素覆盖和 RGB 判据后，再核对其他脸颊和浅色材料。关键测区未通过保留失败，不用来凑训练样本。现有文件检查器可核对四态是否完整并检查重复文件。设备和人已就绪时，每组试拍、显影和单组预检按原估计预留 20–30 分钟，补拍另算。 [四态预检入口](../../experimental/adaptive-reference-20261113/audit_capture_edit_pairs.py) · [已有试拍预算](2026-11-29-warmth-light-sign-bound.md)

目前有可重复的作者配方重放和强光反例。新的普通双图候选仍需在方向和幅度相近的拍摄干扰下，同时做到少误染和有风格。有据可用的独立人像素材数量仍不足，未启动新训练。 [真实作者配方的重放](2026-12-03-pixls-creator-gold200.md) · [完整画质和课程交付边界](2026-12-03-portrait-delivery-handoff.md)

## 复验

从 30 张已登记显影 PNG 读取已有像素，两遍比较分别耗时 3.53 和 3.25 秒。两个完整报告逐字节一致。单独从各测区按标量中位数、向量范数和点积重算 52 项，并复查两个旧正控和一个旧负控。没有生成或打分新的映色成片。完整检查数据保存于本机 `outputs/adaptive-reference-20261113/opposed-capture-edit-admission-a/results.json`。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$e;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
& $py "$e/audit_opposed_capture_edit_admission.py" $b "$b/opposed-capture-edit-admission-new-a"
& $py "$e/audit_opposed_capture_edit_admission.py" $b "$b/opposed-capture-edit-admission-new-b" --reverse
```
