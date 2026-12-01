# 连续暖调能正确生成，未编辑参考仍触发错误曝光

离线候选用一张参考估计冷暖与曝光，再在目标原图上生成效果。Clemons 的 50 个暖调开关分项，两种拟合都全部通过，稳定 1.3 和研究 13 号分别为 37／50 与 12／50。四个目标与参考组仍都未完整通过。模型经常把原始拍摄亮度当成有意曝光，导致脸和浅色背景的绝对结果偏离预期。增加同图开关差监督没有减少这类失败，结束这套读出方法。[事前协议及 EGM 复核](../../experimental/adaptive-reference-20261113/paired-style-response-protocol.md) · [已有两版成片](2026-12-01-clemons-frontal-warmth.md)

## 已经能生成什么

用 18 位参与者的 455 张本机原始预览，每张做冷、暖、亮、暗的九个交叉状态，共 4,095 个有已知参数的输入。所有预览都有足够像素参与完整九态拟合。绝对拟合与配对拟合使用相同输入、特征、强度和目标渲染。配对拟合只增加同图开关预测差的约束。已知暖色量的控制，在两个目标均逐像素复现原定目标效果。普通预测只读目标和一张参考，已知增益、开关标签和区域仅供离线诊断。

| 目标／参考组 | 配对臂暖调响应通过 | 未编辑状态最坏色度差，绝对拟合 → 配对拟合 | 最坏绝对 RGB 误差，绝对拟合 → 配对拟合 |
| --- | ---: | ---: | ---: |
| Gros／09 | 20／20 | 2.87 → 3.91 | 12.57 → 17.13 |
| Gros／10 | 20／20 | 2.22 → 2.06 | 19.33 → 19.48 |
| Linus／09 | 5／5 | 2.11 → 2.80 | 8.92 → 12.39 |
| Linus／10 | 5／5 | 1.25 → 1.21 | 13.89 → 13.97 |

误差单位为 RGB8。绝对误差覆盖未调时接近目标原图、开态时接近固定轻暖目标两项。两臂均为 50／50 个响应分项，且四组均未过完整及绝对端点联合门槛。配对臂还让 Gros／09 的未编辑色度跨过 3 RGB8 的上限。已用开发中的两位 Clemons 人物整人留出，仍来自同一采集档案。[全部逐组证据](2026-12-02-paired-style-response-evidence.json) · [Linus 未编辑参考的实际输出](../../outputs/adaptive-reference-20261113/paired-style-response-a/linus/clemons10/10-3245-off.png) · [同状态的加暖输出](../../outputs/adaptive-reference-20261113/paired-style-response-a/linus/clemons10/10-3245-on.png)

## 判断错在参考照片的起点

合并报告原尺寸缩图的数值预检。配对臂的原始参考，Clemons 09、10 和外部 Gros 分别只有 1／5、0／5、0／6 同时被判断成无暖色和无曝光。转存 JPEG 后三个组均为零。有意暖调的开关差在两档编码均通过全部 16 项。Gros 六项有意压暗的幅度和串轴限制均未通过。Clemons 10 的五张未编辑参考全部被判到最大正曝光 `+0.24`，所以开关差对了，整张人像仍被错误提亮。

Mairi 的暖色和另一作者的压暗在实际成片中保留方向，两张目标的三处脸颊均达到各自的可测变化。两张目标复用同一个各自的作者开关，且 Mairi 曾用于确定受控暖色量。两张 Mairi 参考都触发了最大负曝光 `−0.24`，方向通过不能证明未误改起点。另一作者的编辑同时改变曝光与 filmic，所以只核验压暗方向。这些已用开发材料仍不能作为独立画质验收。[Mairi 作者参考](2026-12-01-portrait-white-balance-choice.md) · [曝光及 filmic 参考](2026-12-01-portrait-author-tonal-edits.md)

这轮把成片的暖调响应从已知控制重放推进到单张参考估计，证据也说明，继续增加同图开关约束没有解决未编辑基线。下一条路线若继续使用这种目标原图渲染，需要新的证据区分自然拍摄曝光与应迁移的曝光。旧暗部提亮、Film B、关键负例、独立图片和视频门槛仍适用，尚未进入产品候选。

## 复现

两遍 CPU 用时约 75.60 秒和 69.20 秒，49 份产物逐字节一致。独立核验用时约 11.09 秒，从 48 张原尺寸 RGB8 文件复算渲染、暖调区域、跨状态色度、绝对端点及作者出片方向。候选 PNG 和完整回执留本机，绝对拟合臂的同渲染结果只保存分数。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/paired-style-response-replay-a"
$b = "$base/paired-style-response-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_paired_style_response.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_paired_style_response.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_paired_style_response.py $base $a $b
~~~
