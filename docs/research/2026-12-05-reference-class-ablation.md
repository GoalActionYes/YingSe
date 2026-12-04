# 替换参考中的同类颜色，仍不能把有用风格留在正确区域

上一轮在公开示例上看到，13 号能让树更绿、天空偏蓝绿，人物和路面也随之变色。这轮把参考某一自动识别类别的颜色换成目标同类的颜色，实测 13 号因此少了什么变化，再只将该差值用于目标同类。用完全相同的作用位置限制原 13 号变化作为对照。八个方向中，这两种方法和原 13 号均完整通过 0 个。 [事前协议](../../experimental/adaptive-reference-20261113/reference-class-ablation-protocol.md) · [上一轮公开案例](2026-12-05-public-local-intent.md)

## 哪些地方改善，哪些地方退化

| 画面与测区 | 原 13 号 | 只限制作用位置 | 替换参考同类颜色 |
| --- | ---: | ---: | ---: |
| 蓝绿天空，手臂相对原图的误差 | 40.14 | 40.14 | 39.21 |
| 树木，绿色方向读数 | 17.68 | 0.00 | 0.00 |
| 树木示例，肤色相对原图的误差 | 31.99 | 31.99 | 6.79 |
| 水面，减少橙色方向的读数 | −5.90 | 0.00 | 0.00 |
| Beyond RGB 左墙，第一档未编辑参考下相对原图的误差 | 21.43 | 19.69 | 0.43 |
| Gros 暖肤冷灯右颊，编辑后相对目标的误差 | 12.36 | 12.36 | 7.86 |
| Film B 冷灯右颊，沿预期风格方向的变化幅度 | 90.0% | 90.0% | −65.2% |

误差与方向读数使用 RGB8。方向正值符合预期，负值表示朝反方向。树木案例的两幅图只找到符合阈值的共同类别「人物」，所以路面能恢复原色，树木的绿色效果也同时消失。蓝绿天空案例找到「天空」和「人物」，天空方向保住了，手臂仍偏色。水面和建筑的目标改色区域也没有合格的共同类别。这里同时存在覆盖不足和着色范围不合适。 [本机天空对照](../../outputs/adaptive-reference-20261113/reference-class-ablation-20261205-a/public/sky/compare.png) · [本机树木对照](../../outputs/adaptive-reference-20261113/reference-class-ablation-20261205-a/public/trees/compare.png)

暖墙第一档关态改善明显，开关之间的风格投影仍不足 1%。第二档左墙关态仍差 4.22 RGB8。暖肤右颊开态改善，但冷灯关态相对原图的误差由 5.61 增至 6.97，开关幅度仍约为预期的 41%。Film B 在有合格共同类别的情况下发生响应反转，原 13 号已经通过的八个评分分项失守。因此即使类别能够被识别，以替换其颜色造成的全局成片差作为该类应得调色，在这套对照上也不可靠。 [本机 Film B 对照](../../outputs/adaptive-reference-20261113/reference-class-ablation-20261205-a/film/01-from-02/compare.png) · [数值和文件身份](2026-12-05-reference-class-ablation-evidence.json)

## 复核与取舍

20 个参考状态均通过原应用重新导出 13 号成片并与已归档结果逐像素一致。正反序两遍分别耗时 130.45 秒和 99.48 秒，共核对 116 份文件。两版的 60 张比较成片、38 张替换参考后的出片、8 张同图 PNG 逐文件一致。其余 10 份文件中，4 张图板逐字节相同，另 4 张图板仅因状态列随输入顺序变化而不同，两份 JSON 的字段顺序和对应哈希也有差异。按两遍各自的列序重建图板，均匹配保存的文件，复读成片重新算出的 24 套分数一致。8 张同图逐像素保持，既有评分测试 4 项通过。

结束用同类颜色替换的差值直接调色。保留浅墙误染降低及 Film B 反转作为一对正反例。若继续使用自动分割，下一步需要独立证据说明什么区域有创作风格变化，以及同一类物体的哪些部分应该保留。当前结果适用于这八个已用开发方向。这轮没有形成达到开发门槛的候选，正式验收尚未启动。

## 本机复现

沿用[已有评分环境](2026-12-04-skin-neutral-relative-cue.md#本机复现)，Python 改用已安装 SegFormer 依赖的视觉研究环境。SegFormer 只在本机使用，脚本核对固定权重、配置和 13 号身份。所需来源为已归档的四个真实方向及公开示例的两图、旧成片和结果回执，不需新下载或训练。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
& $py "$r/probe_reference_class_ablation.py" $base "$base/reference-class-ablation-recheck-a"
& $py "$r/probe_reference_class_ablation.py" $base "$base/reference-class-ablation-recheck-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~