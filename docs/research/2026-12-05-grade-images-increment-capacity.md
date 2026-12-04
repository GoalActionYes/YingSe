# 混合两套自动出片的颜色变化，肤色仍无法达到原风格

Grade Images 先前减轻了 Gold 200 室内浅墙的误染。为判断这套外部工具能否补足 13 号的风格方向，本轮固定四个真实作者开发方向，分别取两套方法在参考图编辑前后产生的出片变化。离线允许为每个像素选择两种变化的混合系数，并让未编辑状态直接保持原图。这个有利条件下，合并两种变化的成片完整通过 **0／4**。 [事前协议](../../experimental/adaptive-reference-20261113/grade-images-increment-capacity-protocol.md) · [实测本机对照](../../outputs/adaptive-reference-20261113/grade-images-increment-capacity-20261205-a/compare.png)

| 目标与测区 | 只用 13 号增量，最小误差成片 | 加入 Grade Images，最小误差成片 | 混合范围内的风格幅度上界 | 允许任意放大反向后的误差下界 |
| --- | ---: | ---: | ---: | ---: |
| Gold 200 室内左脸颊 | 7.75 | 7.75 | 30.0% | 3.28 |
| Gold 200 室外右脸颊 | 26.47 | 18.47 | 42.8% | 4.40 |
| REPID 0804 脸部 | 8.75 | 6.81 | 60.7% | 1.18 |
| REPID 1831 脸部 | 10.56 | 6.51 | 68.2% | 0.72 |
| REPID 1831 浅色区 | 12.09 | 3.60 | 89.5% | 2.37 |

误差单位为 RGB8 MAE，上限 3。风格幅度下限为 75%。放宽的幅度上界允许忽略色域再加上取整余量，低于 75% 时正常混合也无法过线。上表四处脸部均被这个上界排除。上界超过 75% 只说明该方向的变化幅度有机会，不能证明对应颜色或整图会达标。 [分项结果与回执](2026-12-05-grade-images-increment-capacity-evidence.json)

Grade Images 提供了能改善 REPID 1831 浅色区的变化，脸部依然缺足够的幅度。Gold 200 室外样片的缺口还涉及颜色方向。即使允许用任意正负系数放大两条变化、忽略色域，右颊和左颊误差下界仍分别为 4.40 和 5.21，超过考虑取整后的 3.5 排除线。已知参考前后图的旧离线重放能在这四个方向过线，可继续作为实际渲染对照。停止学习这两套固定增量的简单混合权重。 [此前的同批作者对照](2026-12-04-canon-authored-cross-scene.md)

## 复现

两遍用时约 43 秒和 40 秒。八张成片、一张图板和数值报告均逐字节一致。与通用线性规划核对 96 个求解结果。从 PNG 重算 40 个区域误差和 40 个幅度上界，既有评分相关测试四项通过。未运行新模型或接入产品。照片、成片和完整数值回执留在本机。

复用[Grade Images 对照环境与归档](2026-12-05-grade-images-safety-search.md#核验与复现)，在仓库根目录执行。

```powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py "$r/probe_grade_images_increment_capacity.py" $b "$b/grade-images-increment-repro-a"
& $py "$r/probe_grade_images_increment_capacity.py" $b "$b/grade-images-increment-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
```
