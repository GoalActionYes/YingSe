# 同色邻域可迁移部分相对反差，换灯时仍会误判

以线性亮度的对数差比较同色邻域，在目标自身的中间亮度两边调整反差。复印室与客厅的两组增强反差达到事前要求。六组合计只通过两组，有意曝光和真实作者调色也未通过回归。复印室的误压暗减轻。实拍灯档变化仍会触发不该发生的反差变化。 [事前协议](../../experimental/adaptive-reference-20261113/relative-edge-contrast-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/relative-edge-contrast-20261205-a/compare.png)

候选从两张普通图中比较局部亮暗，保持目标原有亮度中位数。色度来自冻结的 13 号成片，在允许的色域内合回。仅保持目标逐像素亮度的对照采用同一色度处理。线性光的常数曝光在局部日志亮度差里可抵消。实拍灯光对局部物体和阴影的影响则大于一个全图常数。 [线性 sRGB 定义](https://www.w3.org/TR/css-color-4/#predefined-linear-srgb) · [此前误压暗对照](2026-12-05-shared-chromaticity-luma.md)

| 开发项 | 13 号 | 保持目标亮度 | 同色邻域反差 |
| --- | ---: | ---: | ---: |
| 6 组有意反差，亮度增量通过 | 0／6 | 0／6 | 2／6 |
| 6 组有意曝光，整图亮度幅度达 75%–125% | 1／6 | 0／6 | 0／6 |
| 4 组真实作者调色，联合通过 | 0／4 | 0／4 | 0／4 |
| 复印室压力例整图误差 | 28.62 | 2.26 | 6.16 |

两组通过分别为复印室、客厅的增强反差，变化幅度达到预期的 80.9% 和 76.1%，亮度增量平均误差为 1.54 和 1.49 RGB8。反差减弱时，三组都未过线。人像增强反差时，原参考和已调参考都触到 0.65 的固定指数下限，变化幅度几乎归零，浅色区误差由 6.43 升到 79.76 RGB8。这组取样足够，但参考和目标的原有影调差异仍主导了估计。 [数值和复核记录](2026-12-05-relative-edge-contrast-evidence.json)

复印室目标的参考从环境光换成客厅单灯时，没有任何后期编辑，候选指数仍从 1.26 降到 0.82，输出的亮度改变量由原版的 0.50 升至 9.86 RGB8。另一方向从 0.76 升至 4.83 RGB8。停止以这种相对亮度比直接决定跨场景反差。两个室内正例保留为对照。普通参考的自动调色仍须同时保持肤色和中性色、真实风格和有意亮度变化。此次未接入软件，也未消费独立验收素材。

## 本机复现

正反序两遍分别用时 92.20 和 86.72 秒。112 张 PNG 与完整报告逐份一致。另从落盘成片复算 303 项区域 RGB 误差、54 项亮度增量及 36 项反差比，验证未裁切且处于测量范围内的合成线性曝光对照。4 项既有工作台回归通过。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_relative_edge_contrast.py" $b "$b/relative-edge-contrast-repro-a"
& $py -X utf8 "$r/probe_relative_edge_contrast.py" $b "$b/relative-edge-contrast-repro-b" --reverse
~~~

沿用[现有 Python 和本机输入归档](2026-12-05-equalizer-embedded-delta.md#复现与复核)。本轮无新增下载和训练，完整作品留本机。
