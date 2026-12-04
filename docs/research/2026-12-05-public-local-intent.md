# 带明确局部调色要求的公开案例复测

用 JarvisAura 论文图 5 的全部四组做普通两图对照。映色只接收目标图和参考图，案例中的局部调色要求用于离线判断。在这些示例中，稳定版 1.3 的方向检查通过 3／4，13 号通过 2／4，但两版均没有同时通过指定区域改色和相邻区域保色。13 号成片减半仍然是 0／4。 [论文图 5](https://arxiv.org/html/2611.32299v1#S4.F5) · [事前协议](../../experimental/adaptive-reference-20261113/public-local-intent-protocol.md)

## 看到什么

| 公开示例中的要求 | 稳定 1.3 | 13 号 |
| --- | --- | --- |
| 让水面少一点橙色 | 水面朝反向变化，白衣改色误差 12.38 | 水面朝反向变化，白衣改色误差 21.61 |
| 让背景树更绿 | 树更绿，邻近路面误差 25.05 | 树更绿，邻近路面误差 26.80 |
| 让天空更偏蓝绿 | 方向符合，手臂误差 14.65 | 方向符合，手臂误差 40.14 |
| 略提亮远处建筑并偏冷 | 两项方向符合，白鞋误差 16.50 | 建筑测区变暗，白鞋误差 7.16 |

表中的误差是保护区相对目标原图的平均绝对 RGB8 差。方向指标和保护区均在出片前登记。保护区尽量保持这一约束来自本项目，论文示例的短句没有逐一要求这些区域零变化。绿向和蓝绿向由通道差检查，没有测人眼感知的饱和度。建筑测区较小，只能支持这块局部的结论。 [全部分项与文件身份](2026-12-05-public-local-intent-evidence.json) · [本机五列对照](../../outputs/adaptive-reference-20261113/public-local-intent-20261205-a/compare.png)

树和天空给出了实际可复用的方向，但旧版没有限制作用位置。水面是另一类错误，单独保护衣服也不会把水面方向改对。远处建筑在两版之间出现方向与保护程度的差异。画质候选需要证明，在确实发生风格变化的位置保住有效方向，在相邻人物和中性色区限制误传。继续只减全图强度不能解释水面这个结果。下一次提出自动方案时，先固定这两种失效各自的正反例，不能把保色和方向合并成单一均值。

## 为什么借用这篇论文

论文采用目标、参考和文字要求三项输入，通过调色参数和 Adobe Lightroom 生成结果，作者另有真实评议环节。这给本项目提供了可看懂的外部局部要求和评审设计参考。论文方法和模型成绩没有用于映色的自动测量。在所核对的论文入口及公开链接中，未找到可运行的 JarvisAura 权重和 Ref-Bench 原始组的下载入口。本轮只取公开图 5 的一个 806,534 字节 PNG。四个目标和参考都是图格裁片，大小 84 × 91 或 84 × 92。作者展示输出只做并排说明，图 5 不提供这四组的对齐专家真值。四组均已使用，只作开发。本项目没有收集真人评分。 [作者论文的方法与评价协议](https://arxiv.org/html/2611.32299v1)

## 本机复现

两遍正序与反序分别约 16.3 秒和 14.9 秒，33 张 PNG 和两份 JSON 逐文件相同。复读全部八张同图导出，均与各自目标逐像素相同。另从落盘成片重新算 16 组方向和保护区分数，既有工作台评分测试四项通过。没有训练或改动软件。素材和完整成片留本机。

在仓库根目录使用[已有工作台评分环境](2026-12-04-skin-neutral-relative-cue.md#本机复现)。本机保存了[原图格](https://arxiv.org/html/2611.32299v1/results.png)，脚本固定源图 SHA-256、图格坐标和模型身份。两遍使用不同的新输出目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$figure = "$base/jarvisaura-public-figure-20261204/results.png"
& $py "$r/probe_public_local_intent.py" $figure "$base/public-local-intent-recheck-a"
& $py "$r/probe_public_local_intent.py" $figure "$base/public-local-intent-recheck-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~