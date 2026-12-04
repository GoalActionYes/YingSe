# 邻域明暗让两张实拍人像的暗部及高光重放达标

在两组已知参考前后图的离线对照中，只看每个像素颜色的重放通过 0／2，加入周边明暗后通过 2／2。婚礼浅墙误差由 7.31 降至 1.09 RGB8，白礼服从约 51% 恢复到 98% 的预期变化。两组都有实际图像作为对照。 [成片并排图](../../outputs/adaptive-reference-20261113/playraw-neighborhood-tone-20261204-a/compare.png) · [事前协议](../../experimental/adaptive-reference-20261113/playraw-neighborhood-tone-replay-protocol.md)

RawTherapee 的暗部及高光工具使用导向滤波平滑调整范围。本轮从既有开发版 sRGB 输入估计感知亮度和两个区段的权重。对照按像素直接取权重，候选用周边亮度引导权重变化。两臂的曲线形式、参数量、参考棋盘样本、正规化和 80% 合成一致。源 RAW 中的高光信息和修图程序的精确工作色域没有传入。两臂只在参考前后图上求每通道六个系数，再重放到目标原图。目标预期图和人工测区用于最终评分。 [RawTherapee 文档](https://rawpedia.pixls.us/shadows--highlights/) · [5.13 源码](https://github.com/RawTherapee/RawTherapee/blob/5.13/rtengine/ipshadowshighlights.cc#L62)

| 测区 | 逐像素 RGB8 误差 | 邻域 RGB8 误差 | 预期方向的幅度，逐像素 → 邻域 |
| --- | ---: | ---: | ---: |
| 婚礼合照整图 | 3.07 | 0.63 | 49.3% → 96.8% |
| 婚礼合照脸部 | 3.86 | 0.71 | 235.5% → 120.7% |
| 婚礼合照浅墙 | 7.31 | 1.09 | 9.5% → 100.9% |
| 婚礼合照白礼服 | 3.00 | 0.11 | 50.8% → 98.0% |
| 室外人像整图 | 1.53 | 0.51 | 76.4% → 102.4% |
| 室外人像脸部 | 1.12 | 0.20 | 133.9% → 96.4% |

两组沿用每区 3 RGB8 的误差线和 75%–125% 的幅度门槛。与同参数对照相比，两方向整图误差都至少改善 0.25 RGB8，已通过的区域均保持通过。未编辑参考的四份拟合逐像素保持目标。这个结果支持保留周边明暗作为该类调整的渲染方案，再用更多已有作者明暗对照确认收益。普通双图还需要识别参考是否包含这类调整，以及合理估计幅度。由于映射会根据周边像素改变，单个普通 CUBE 不能完整保存它。 [上一轮实际工作台和三次重放](2026-12-04-playraw-shadows-highlights-pair.md)

## 复验

两遍以相反顺序运行。四张出片、一张图板和一份数值报告逐字节一致。独立从保存的 PNG 复算 22 条区域误差与响应，并检查通过与退化限制。合成控制包括均匀图上的权重一致、同色像素在不同背景时的权重差、无编辑逐像素保持。现有产品源码、权重和工具依赖无变化，未用独立评估素材。 [数值和图件哈希](2026-12-04-playraw-neighborhood-tone-replay-evidence.json)

沿用[前一轮环境](2026-12-04-playraw-shadows-highlights-pair.md#复验)，使用原先保存的参考成片和工作台回执，无需重新读取 RAW。

```powershell
$base='outputs/adaptive-reference-20261113'
$driver='experimental/adaptive-reference-20261113/probe_playraw_neighborhood_tone_replay.py'
& .tools/adaptive-env/Scripts/python.exe $driver "$base/playraw-shadows-highlights-20261204-a" "$base/playraw-shadows-highlights-workbench-20261204-a" "$base/playraw-neighborhood-tone-repeat" --reverse
```
