# 扣除目标颜色分布能减轻部分误染，风格传递仍不足

固定六个真实作者开发方向。每个目标分别搭配未编辑参考和同一参考的作者调色版。两个新方法各自从普通两张图生成同规格全局查色表，按 80% 强度合成，预测先落盘。第一种只看参考颜色密度，第二种从参考对数密度中扣除目标对数密度。对照为 13 号的既有出片及其减半混合。两种新方法和两种基线的完整通过数均为 **0／6**。 [事前协议](../../experimental/adaptive-reference-20261113/colour-density-ratio-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/colour-density-ratio-20261205-a/compare.png)

| 目标及测区 | 13 号 | 13 号减半 | 只看参考密度 | 扣除目标密度 |
| --- | ---: | ---: | ---: | ---: |
| 白砖墙，未编辑参考下的墙面误差 | 51.27 | 25.50 | 3.41 | 3.45 |
| 白砖墙，切换参考后的墙面风格幅度 | 132.5% | 66.5% | 45.1% | 45.0% |
| 白砖墙，切换参考后的脸部风格幅度 | 22.2% | 11.1% | 32.8% | 33.3% |
| Gold 200 室内，未编辑参考下的中性色误差 | 5.46 | 2.86 | 3.29 | 1.11 |
| Gold 200 室外，作者调色参考下的右脸颊误差 | 25.10 | 28.77 | 30.60 | 29.85 |
| REPID 1831，作者调色参考下的脸部误差 | 8.54 | 12.27 | 15.87 | 15.97 |

误差单位为 RGB8 MAE，越低越好。区域误差上限为 3。风格幅度使用参考切换时成片变化在预期编辑方向上的投影，既有风格门槛为 75%–125%。两组 Filmic 对照将切换差纳入原联合门槛。Gold 200 和 REPID 沿用两态各自的区域门槛，切换差单独报告。扣除目标密度后，仅 Gold 200 室内的未编辑态所有测区过线；该例右脸颊在作者调色参考下的误差为 24.40，高于 13 号的 15.80。 [全部比较结果和哈希](2026-12-05-colour-density-ratio-evidence.json)

白砖墙的误染减轻大部分在只看参考密度时已经出现。扣除目标密度主要改变基准颜色。在固定目标下，换参考前后使用的是同一个目标梯度，两条原始移动方向求差时它会抵消。后续的限幅、色域约束和取整仍能改变实际差值。六个整图的实测风格幅度相对只看参考密度变化都不到 1 个百分点。Gold 200 室内表明这一扣除可以帮助部分中性色保色，室外脸颊与两组 Filmic 保留了有意风格未传到位的反例。

结束本轮固定密度比方案。后续值得验证的新增信息必须能指明参考图里有意改变的色彩或明暗关系，并在相同目标上产生新的有效方向。既有作者前后图配对重放可提供离线正例。参考输入和目标在正式推理中仍采用普通双图。这批图用于开发，正式独立素材没有用于出片或选型。

## 复现与验证

沿用[上轮人像与 Filmic 对照环境](2026-12-05-log-affine-colour-replay.md#复现与复核)，增加已存在的 SciPy 环境。正序 28.17 秒，反序 27.90 秒，含读取固定输入、出片、评分和图板。两遍 37 张 PNG 与两份 JSON 逐字节一致。十二张同图结果与原始像素一致。合成参考移动为（+12，0，−12），扣除目标分布后的目标中位变化为（+7，0，−7）。另从落盘图片复算 312 项区域误差及对应幅度，四项现有工作台测试通过。此计时覆盖开发图片脚本。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_colour_density_ratio.py" $b "$b/colour-density-ratio-repro-a"
& $py -X utf8 "$r/probe_colour_density_ratio.py" $b "$b/colour-density-ratio-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~
