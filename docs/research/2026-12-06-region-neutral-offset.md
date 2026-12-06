# 人物和背景分开取色能减轻串色，仍会误改真实肤色

本轮从普通目标图和参考成片估计需迁移的色度。用固定自动分割分别取人物和环境的低彩度像素，在共同明暗范围内比较中位色度。全图对照采用同一计算但只估计一个偏移。两臂沿用 13 号实际输出的逐像素明暗。人工区域和作者成片只在落盘后参与评分。 [事前协议](../../experimental/adaptive-reference-20261113/region-neutral-offset-protocol.md) · [本机局部开关图板](../../outputs/adaptive-reference-20261113/region-neutral-offset-20261206-a/controlled.png)

| 目标与指标 | 13 号 | 全图取色 | 分区取色 |
| --- | ---: | ---: | ---: |
| 白球服，人物近中性色偏差 | 5.47 RGB8 | 6.32 RGB8 | 1.89 RGB8 |
| 白球服，背景冷调方向 | 70.9% | 89.8% | 86.2% |
| 785，人物近中性色偏差 | 2.30 RGB8 | 6.16 RGB8 | 2.20 RGB8 |
| 785，背景冷调方向 | 41.5% | 82.0% | 87.9% |
| 8021，人物近中性色偏差 | 2.93 RGB8 | 2.33 RGB8 | 1.45 RGB8 |
| 8021，背景冷调方向 | 46.4% | 27.6% | 33.9% |
| 四对背景冷调，人物与背景均通过 | 0／4 | 0／4 | 0／4 |
| 六对全图冷调，响应符合预期 | 4／6 | 3／6 | 2／6 |
| 两对无人，空开关逐像素保持 | 2／2 | 2／2 | 2／2 |
| 四对真实作者编辑，完整通过 | 0／4 | 0／4 | 0／4 |

白球服的背景方向进入原来的 75%–125% 区间，人物近中性色误差仍高于 1.5 RGB8。8021 达到人物保色要求，背景只得到约三分之一的预期冷色。四套有人局部开关都得到有效的自动人物和环境估计，不能把这些失败归为没有分出人物。真实 Gold 200 室内的未编辑参考使目标右颊的误差从 1.96 变为 9.19 RGB8，另一张 Gold 200 人像的右颊从 1.63 变为 9.03。REPID 0804 的作者成片在参考人物/环境样本不足时回全图，整图误差仍为 15.50 RGB8。 [本机真实作者图板](../../outputs/adaptive-reference-20261113/region-neutral-offset-20261206-a/authors.png)

结束固定的分区中位色度取色。它把受控冷色更准确地分给部分背景，却把真实场景之间已有的肤色与环境差，当成了参考风格的一部分。旧分区平衡保留了错误的全图色度，这次替换全图色度也没有消除真实拍摄内容的影响。保留白球服及真实人像的成片，下一次比较仍要同时使用背景冷调和真实作者关态。公开的 CanonCGT 和 Colourway 已分别在本项目出过普通双图反例，GradeStudio 的直接语义迁移也做过筛查。其当前公开页面明确保留全部权利，本轮只复用映色内已有的研究组件。 [本机 CanonCGT 复验](2026-12-04-canon-authored-cross-scene.md) · [本机 Colourway 复验](2026-11-19-colourway-film-b.md) · [本机 GradeStudio 历史记录](2026-11-17-gradestudio.md) · [GradeStudio 当前许可说明](https://github.com/LivDevGit/GradeStudio#license)

## 复现与核验

正反序分别用时 34.44 秒和 33.44 秒。52 张成片及两张图板逐张哈希一致，两份数值记录相同。另从落盘图复算局部背景、人物及作者区域误差，逐张核对编码亮度与 13 号的偏差不超过 0.494 RGB8。4 项既有工作台评分测试通过。没有接入课程版，也没有打开独立保留集。 [数值与哈希](2026-12-06-region-neutral-offset-evidence.json)

沿用 [现有 Python 与 CUDA 配置](2026-12-05-bilateral-face-light.md#复现)，并保留脚本要求的本机分割权重。运行时不下载。

~~~powershell
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_region_neutral_offset.py" $b "$b/region-neutral-offset-repeat" --reverse
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 -m unittest -q test_warmth_development_workbench
~~~
