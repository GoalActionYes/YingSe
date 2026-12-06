# 低变化取样在其他来源中没有保住原有通过项

上一轮在四个开发方向上用颜色较平稳的像素拟合参考前后，修复了一个室外脸颊偏差。这轮保持取样规则、三次拟合、强度和评分门槛，增加八个已归档的跨场景方向。其中四个换用 REPID 的额外室内原片，两个使用另一位作者在 darktable 的 Gold 200 样式，两个为另一拍摄来源和风格的 Leniwiec 对照。两张 Grain Archive Gold 200 的 RAW 与上一轮有重复，只有配方及显影流程不同。 [事前协议](../../experimental/adaptive-reference-20261113/preview-sampling-transfer-protocol.md) · [上一轮成片](2026-12-06-preview-sampling-mix.md) · [本机复验图板](../../outputs/adaptive-reference-20261113/preview-sampling-transfer-20261206-a/compare.png)

| 参考来源及编码 | 完整原尺寸配对 | 256 全格 | 256 同量等距 | 256 同量低变化 |
| --- | ---: | ---: | ---: | ---: |
| REPID，PNG | 4／4 | 4／4 | 4／4 | 4／4 |
| REPID，JPEG 95 | — | 2／4 | 2／4 | 2／4 |
| Grain Archive，PNG | 1／2 | 1／2 | 1／2 | 0／2 |
| Grain Archive，JPEG 95 | — | 1／2 | 1／2 | 0／2 |
| Leniwiec，PNG | 0／2 | 0／2 | 0／2 | 0／2 |
| Leniwiec，JPEG 95 | — | 0／2 | 0／2 | 0／2 |

表中为联合通过方向。JPEG 是对同一张 256 小参考的受控转存，品质 95、四四四色度取样。完整配对使用原尺寸归档，无 JPEG 转存臂。所有参考均通过各自的几何检查，全部未编辑成片逐像素保持。 [数值与文件指纹](2026-12-06-preview-sampling-transfer-evidence.json)

具体退化发生在实际成片中。Grain Archive 的室内左颊在 PNG 中由 76.6% 的风格幅度降至 73.8%，也从 JPEG 的 76.2% 降至 74.4%，两种输入都跌破 75% 门槛。REPID 双人照由 1831 参考时，JPEG 脸部误差从 1.59 升至 2.35 RGB8。Leniwiec 白墙 PNG 从 40.61 升至 51.14，虽然参考侧留格误差从 2.81 降至 2.02，目标侧仍明显退化。完整配对的同处误差也有 23.67。Leniwiec 暗场的非预期纯黑在 JPEG 全格和低变化各有 1,846 像素。

固定取样没有通过跨来源门槛，保留上一轮的四个正例及本轮的所有退化。完整参考前后在当前部分显影风格中也不足以稳健重放。该问题已有完整颜色覆盖和场景线性颜色实验，不能单凭继续加取样点或重复缩图选择解决。下一项应把观察到的编辑和它在新场景里需要产生的变化分别核实。当前无可替换更新，独立画质与真人、视频验收保持。 [全色域反例](2026-12-05-film-stock-atlas.md) · [显影中间状态](2026-12-05-film-stock-working-state.md)

## 复验

正序和反序的 112 张预测、1 张对照图和 2 份数值回执逐字节一致。从落盘成片独立复算 546 项区域评分及 56 份暗区检查。4 项已有工作台评分回归通过。图片、测区与完整回执留在本机，Git 只保存本轮脚本、摘要和哈希。

复用三个原有素材归档和工作台环境。运行时使用新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& .tools/adaptive-env/Scripts/python.exe -X utf8 -W 'error::RuntimeWarning' "$r/probe_preview_sampling_transfer.py" $b "$b/preview-sampling-transfer-repro-a"
& .tools/adaptive-env/Scripts/python.exe -X utf8 -W 'error::RuntimeWarning' "$r/probe_preview_sampling_transfer.py" $b "$b/preview-sampling-transfer-repro-b" --reverse
~~~
