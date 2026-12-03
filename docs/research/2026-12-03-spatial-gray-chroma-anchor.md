# 用局部中灰校正偏色的成片结果

在 13 号的同一空间网格中输入虚拟中灰，可以测出各处自己的色度偏移。只移除其中的空间差异后，两个作者压暗对照保持了原先的明暗方向和幅度，但白砖墙的未编辑参考误差从 **89.88 增至 90.88 RGB8**，三种比较方法在 26 张可评分成片中均无完整通过。结果支持停止这项空间校正。 [事前协议](../../experimental/adaptive-reference-20261113/spatial-gray-chroma-anchor-protocol.md) · [本机成片](../../outputs/adaptive-reference-20261113/spatial-gray-chroma-anchor-a/compare.png)

## 如何拆开局部偏色和整体风格

从同一目标和当前参考生成的缓存网格中重放正常 13 号输出，再另外渲染一张等尺寸 RGB8 中灰图。以 BT.709 Y′ 分离其色度。先减去中灰渲染的全图平均色度，只保留各位置相对全图的偏移，再按 80% 从正常成片扣除。色域不足时只缩短这一步的修正向量，逐像素控制量化后的 Y′ 差不超过 0.5 RGB8。合成对照中的统一色偏保持不变，左右不一致的中灰偏色得到预期方向的修正。与过去从成片统计量扣统一偏移相比，这次移除的是对同一虚拟输入测得的空间变化。与依赖参考编辑前图的重放相比，这一计算只使用当前两图已有的网格。 [旧整体亮度平移](2026-12-02-target-midlight-anchor.md) · [旧开关网格重放](2026-12-03-preclip-warm-grid-replay.md)

固定 18 张 Signature Edits 的冷暖与未编辑参考成片、8 张 Gros 实拍换灯与开关成片及 4 张作者压暗压力例。用同一批 13 号正常成片直接比较，并按原规则保留固定减半。导出回执记录了 30 张候选之后才读离线目标，整图、肤色、浅色区域、响应和退化沿用原门槛。作者压暗没有跨场景目标真值，只检查候选是否保住 13 号的已有明暗响应。 [冷暖对照](2026-12-03-signature-portrait-opposed-grades.md) · [换灯对照](2026-12-03-target-lamp-crossed-look.md) · [作者压力例](2026-12-01-portrait-author-tonal-edits.md)

## 可见收益与退化

| 目标和测区 | 原 13 号 | 中灰校正 | 固定减半 |
| --- | ---: | ---: | ---: |
| 白砖人像，暗场未编辑参考，白砖墙绝对误差 | 89.88 | 90.88 | 44.88 |
| 同组，暗场未编辑参考，肤色绝对误差 | 50.16 | 48.83 | 25.07 |
| 同组，暗场暖调参考，肤色暖调响应 | 6.7% | 3.8% | 3.4% |
| 暗场人像，柱旁暖调参考，浅色上衣暖调响应 | 84.5% | 44.2% | 42.0% |
| Gros 基础灯目标，换灯参考右颊，有意编辑响应 | 79.0% | 70.5% | 39.6% |

绝对误差以平均绝对 RGB8 码值计，响应百分比从同一参考的开关差计算。以 75%–125% 响应门槛计，有六个区域响应新通过，四个原通过项失去。Gros 暖灯目标左颊的未编辑两灯输出色度差增加 **1.36 RGB8**，超过预先约定的 1 RGB8 退化限制。两组作者压暗的 Y′ 步进为 −8.43→−8.50、−8.00→−7.93，方向和幅度均保持。这说明可以单独调整色度并保住既有明暗，但保住明暗无法补上冷暖风格和绝对成片质量。 [全部测区与哈希](2026-12-03-spatial-gray-chroma-anchor-evidence.json)

全部实图中，候选和正常 13 号的整图平均绝对差介于 0.52 与 1.59 RGB8。此结果只支持拒绝这项固定空间校正。它不检验是否能针对参考意图估计新的全局或局部调色方向。后续不为这种校正搜索中灰位置或加大改色量。

## 复现

两遍用时 36.89 与 36.49 秒。缓存网格重放逐像素恢复全部 30 个旧成片。另核对 30 个候选和总对照图的正反序哈希、逐像素亮度边界、248 个绝对误差、140 个预期响应和 4 个作者明暗步进。最大逐像素 Y′ 偏差 0.4986 RGB8。既有工作台的同图恒等仍由原入口提供，实验只另做常量场控制。应用未接入此项处理，渲染时间不代表完整视频速度。

```powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_spatial_gray_chroma_anchor.py'
& $python $script $base "$base/spatial-gray-chroma-anchor-check-a"
& $python $script $base "$base/spatial-gray-chroma-anchor-check-b" --reverse
```
