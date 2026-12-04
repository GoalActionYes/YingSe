# 两张普通输入仍不能可靠重放这一类明暗调整

在原先离线重放通过的两个方向中，使用普通参考时正确接收一个编辑状态，漏掉另一个。最终完整通过 0／2。六张来自真实换灯对照的未编辑参考中，五张触发了调色。固定给两张目标都应用同一个渲染也为 0／2。当前停止这套邻域权重判断和固定跨场景幅度。 [事前协议](../../experimental/adaptive-reference-20261113/playraw-neighborhood-tone-readout-protocol.md) · [普通输入成片](../../outputs/adaptive-reference-20261113/playraw-neighborhood-readout-20261204-a/compare.png)

校准只使用已核验的三份 FiveK RAW，按原侧车中的同一节生成开关。婚礼合照和室外近景及三个真实换灯来源均未进入校准。推理从一张参考计算亮度四分位内的邻域权重变化，用预先固定的 0.5 投影门槛判断是否应用同一暗部及高光渲染。使用已有 80% 合成，程序只在评分阶段读取预期成片。冻结的 13 号和固定减半结果另作对照。结果仅针对这一种闭集调整，沿用原开发门槛。

| 参考状态 | 自动判断结果 | 成片完整通过 |
| --- | --- | ---: |
| 两张未编辑参考 | 均保持目标原色 | 2／2 |
| 两张有意编辑参考 | 接收 1 张，漏掉 1 张 | 0／2 |
| 六张真实换灯参考 | 只有 1 张保持目标原色 | 5 张触发调色，其中 1 张越过原区域误差线 |

正确识别婚礼照的编辑后，室外近景脸部的误差由 13 号的 25.90 降到 0.61 RGB8，但预期调色方向的幅度只有 66.3%，亮近中性色也只保留 56.9%。婚礼目标的浅墙在漏判时保持原图，误差 7.92 RGB8。即使绕过判断固定开启，浅墙误差仍有 5.00 RGB8，风格幅度只有 36.9%。真实换灯的 MIT 一档触发之后最大测区误差为 3.38 RGB8。未编辑保色与有意编辑幅度应继续同时验收。

上轮已知参考前后图时，两组逐方向重新拟合的渲染仍是有效的开发对照。本轮说明，用另外三张照片校准一套固定系数无法自动复现该收益。继续固定分类或调门槛缺少依据。若有新的可用证据，应分别验证能否识别调整和能否在另一场景给出正确幅度。现有产品功能、独立验收、真人评价与视频目标仍按原要求进行。 [上一轮已知参考条件](2026-12-04-playraw-neighborhood-tone-replay.md)

## 复核与复现

初次显影在 a0008 遇到 RawTherapee 已旋转像素但仍携带原 EXIF 方向的情况。用发布缩略图的纵横比核对实际方向，保留 ICC 并使用已定向像素重新显影。两遍显影的六张标准 PNG 和输入回执逐字节一致。正式两遍推理的 15 张 PNG 和两份报告逐字节一致。独立复核出片哈希、门槛判定和六个换灯分支。原始照片、运行环境、拟合系数和完整出片留本机。 [数值与哈希](2026-12-04-playraw-neighborhood-tone-readout-evidence.json)

沿用[已知参考前后图的环境](2026-12-04-playraw-neighborhood-tone-replay.md#复验)。使用原冻结目录中的三张 FiveK RAW、对应发布缩略图、两份 PP3 和 RawTherapee 5.13。以下分别使用新目录。

```powershell
$base='outputs/adaptive-reference-20261113'
$driver='experimental/adaptive-reference-20261113/probe_playraw_neighborhood_tone_readout.py'
$rawCli=Get-ChildItem "$base/rawtherapee-sky-pair-v1/runtime" -Filter rawtherapee-cli.exe -Recurse | Select-Object -First 1 -ExpandProperty FullName
$calibration="$base/playraw-neighborhood-calibration-repro"
$python='.tools/adaptive-env/Scripts/python.exe'
& $python $driver prepare $base $rawCli $calibration
& $python $driver run $base $calibration '45f12c77b6a9f1f1a0330989686671e4690fb422a0155b4af2ba88e5f6c74274' "$base/playraw-neighborhood-readout-repro" --reverse
```
