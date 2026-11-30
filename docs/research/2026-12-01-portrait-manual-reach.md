# 现有手动微调能减轻人像参考偏色，仍留有肤色与背景的冲突

在一组已用的跨人物照片上，现有基础控件与橙色 HSL 组合把最坏未调参考的偏色从 16.42 降到 7.83 RGB8。暖灯参考有意加暖时，目标右颊却离预期更远。暖调、冷调、暗部提亮三个组合都未通过完整门槛。这次通过正常工作台导出，参数由离线程序使用已知预期成片和人工测区选定。[事前协议](../../experimental/adaptive-reference-20261113/portrait-manual-reach-protocol.md) · [摘要、参数和哈希](2026-12-01-portrait-manual-reach-evidence.json)

## 实际比较

固定同一张目标人像和另一位人物的两档实拍参考。各参考分别保留未编辑版，或用已登记的全局配方做暖调、冷调和提亮暗部。13 号分析只收到目标原图和一个参考状态。离线拟合使用目标的预期配方成片和已有双颊、两侧白幕测区。两个手动臂分别开放五项全局基础参数和叠加橙色 HSL 的八项参数，每种状态各择一组数值。拟合和评分使用隔开的 16 像素棋盘块。三种风格共用相同的两张未编辑参考及对应输出。全部微调保持 80% 参考强度。[上一轮固定的素材与基线](2026-11-30-partial-palette-transport.md) · [本机暖调成片对照](../../outputs/adaptive-reference-20261113/portrait-manual-reach-a/golden-hour.png)

| 输出 | 完整风格组 | 完整测区组合 | 最坏未调参考偏色 | 最坏已调参考误差，暖／冷／提亮 |
|---|---:|---:|---:|---:|
| 13 号默认 | 0／3 | 0／15 | 16.42 | 13.76／14.54／17.97 |
| 13 号统一减半 | 0／3 | 0／15 | 8.24 | 10.35／7.34／11.59 |
| 基础控件 | 0／3 | 0／15 | 12.82 | 9.63／12.44／9.38 |
| 基础加橙色 HSL | 0／3 | 1／15 | 7.83 | 9.43／9.16／6.79 |

数值越小，成片越接近未编辑原图或目标预期成片。最大误差取整图、双颊和双白幕五个区域及两档灯。留出块的全通过数、测区通过数和全图测区一致。唯一达到全部分项的测区出现在冷调。开关响应、跨灯稳定、肤色和白幕分别保留在摘要中。边界沿用 3 RGB8 及 0.75–1.25 风格幅度区间。[冷调成片](../../outputs/adaptive-reference-20261113/portrait-manual-reach-a/cooler.png) · [提亮成片](../../outputs/adaptive-reference-20261113/portrait-manual-reach-a/lift-shadows.png)

暖调例说明了为什么仍不适合接入自动功能。右白幕在两张未调参考下的偏色由 16.42／13.41 降至 1.97／2.16。暖灯的有意暖调参考下，目标右脸颊误差却由 2.49 增至 9.43，风格响应由预期的 63% 降至 19%。在同一次暖灯变化里，右白幕的风格响应则达到预期的 174%。基础臂也存在退化，在两档未调参考下都增大了部分脸颊的误差。单看背景恢复或整图均值，会漏掉这些问题。

## EGM 复核

EGM 独立审查指出，允许橙色 HSL 的一臂从已拟合的基础值继续搜索，因此增量可能来自给基础参数更多搜索机会。补做两项离线复核。第一项从同一基础值出发，按相同档位和轮次只继续搜索基础项，最坏未调参考误差为 12.84，三种风格仍均未通过。第二项固定组合成片使用的基础值，将其橙色 HSL 清零，最坏未调参考误差升到 20.98。这表明橙色控件在这套参数里确有作用，也受基础值配合影响。两项复核使用已核对的浮点合成重算。原定四组正常导出的比较及门槛均保留。

此轮只覆盖两位已用人物、三项固定配方、指定控件范围和有限搜索。它支持结束这组参数搜索。现有的空间调色渲染可作为后续实验手段，其自动定位与改色依据仍需要普通双图证据。下一轮优先找有不同肤色和环境、同时带可核验调色意图的实拍来源，再检查这一冲突能否跨来源重现，并观察原始参考中哪些信号有助于减小误判。[先前的局部微调实验](2026-11-20-local-manual-color-scope.md) · [人像阶段安排](2026-11-30-portrait-next-milestone.md)

## 核验与复现

正常入口两遍分别用时 59.47 和 62.67 秒，48 个报告和 PNG 文件逐字节一致。每遍包含 32 张跨人物的实际 PNG 导出和一张同图导出。全部 80% 默认出片与前一项研究的已登记 PNG 字节一致。同图出片逐像素保持目标，两组手动成片与既有渲染的逐像素重算一致。独立从落盘图复算 1,440 项指标。工作台四项基础检查和手动调色八项现有测试通过。本轮使用已用素材，没有训练，画质升级、独立验收、真人评价和新视频性能仍待验证。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_manual_reach.py $base "$base/openstill-look-intake-source" "$base/portrait-manual-reach-new-a"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_manual_reach.py $base "$base/openstill-look-intake-source" "$base/portrait-manual-reach-new-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_manual_reach.py "$base/portrait-manual-reach-new-a" "$base/portrait-manual-reach-new-b" "$base/portrait-manual-reach-new-audit" $base
~~~
