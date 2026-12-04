# 参考色块的空间排列未能区分换灯与后期暖调

用同一张参考的相近亮度色块打乱位置作对照。该读数能识别合成图案的排列，却不能稳定区分实拍换灯和同款后期暖调。白墙与人像的 16 张主对照均回退，八套原尺寸成片合计 32 张逐像素沿用 13 号。原有偏色及风格不足没有改善。结束这套固定读数。 [事前协议](../../experimental/adaptive-reference-20261113/reference-patch-layout-protocol.md)

## 所用信息及结果

前一轮在平滑区域仍测到局部相似的换灯和后期暖调之间的空间差异。本轮用单张参考，只看相距固定位置的平滑色块色度差，并与保留每个亮度分箱色度分布的置换比较。与直接读边缘差或把目标块匹配到另一张图不同，置换基准来自当前图像自身。预测只用此读数，读不出时采用相同输入的 13 号归档。已知暖调配方用于闭集出片，目标答案和人工区域仅用于评分。 [平滑区配对诊断](2026-12-05-matched-lamp-chroma-floor.md) · [旧边缘方法](2026-11-20-capture-chroma-edges.md)

| PNG 参考来源 | 原灯未编辑 | 原灯加暖 | 换灯未编辑 | 换灯加暖 |
| --- | ---: | ---: | ---: | ---: |
| MIT 白墙 | 0.5412 | 0.5362 | 0.5670 | 0.4123 |
| Gros 人像 | 0.0087 | 0.0042 | 0.2840 | 0.3180 |
| Beyond RGB | 0.6207 | 0.5905 | 0.5778 | 0.5093 |
| Kingston | 0.5758 | 0.6973 | 0.6791 | 0.7398 |

Gros 的同一配方在两种灯光下使读数往反方向变化，JPEG 85 下也如此。MIT 的两类间隙只有 0.0050，低于事前的 0.02。两次跨来源校准都没有可用阈值。所有 28 张参考至少有 462 对可测色块，缺少色块对不是这次拒绝出片的原因。合成渐变为 0.9533，打乱后为 0.0351，同色图无法得分。合成结果只说明读数对排列敏感。

| 成片检查 | 原 13 号与本轮结果 |
| --- | --- |
| MIT 左墙，PNG 换灯状态 | 未编辑误差均为 15.68 RGB8，风格响应均为预期的 64.0%。 |
| Gros 左脸颊，PNG 换灯状态 | 未编辑误差均为 4.44 RGB8，风格响应均为预期的 57.5%。 |
| Kingston 参考应用到 MIT 左墙 | 未编辑误差均为 6.95 RGB8，风格响应均为预期的 39.7%。 |
| Kingston 参考应用到 Gros 左脸颊 | 未编辑误差均为 16.89 RGB8，风格响应均为预期的 24.0%。 |

主对照完整通过 0／4。两组压力来源未新增退化是因为全部输出沿用原版。此轮排除在现有来源中用固定亮度分箱空间相关度可靠区分换灯与已知暖调。已知配方在不同拍摄光照下改变读数的方向，增加相同读数的训练轮次没有相应依据。正式独立评估、自然反馈及新候选视频均没有进入本轮。 [逐图读数与哈希](2026-12-05-reference-patch-layout-evidence.json)

## 复现

沿用[已固定的 CPU 环境、归档及色表](2026-12-05-mit-complete-lamp-screen.md#复现)。两遍分别用 26.06 和 25.55 秒，正序与逆序的报告、32 张成片、8 张图板逐字节一致。32 张成片另与原版 PNG 逐像素核对。四项既有工作台测试通过。输入、成片与图板留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_patch_layout.py" $b "$b/reference-patch-layout-repro-a"
& $py -X utf8 "$r/probe_reference_patch_layout.py" $b "$b/reference-patch-layout-repro-b" --reverse
& $py -X utf8 -m unittest -q test_warmth_development_workbench
~~~

本机并排图见 [MIT 白墙](../../outputs/adaptive-reference-20261113/reference-patch-layout-20261205-c/mit/png/compare.png) 与 [Gros 人像](../../outputs/adaptive-reference-20261113/reference-patch-layout-20261205-c/gros/png/compare.png)。
