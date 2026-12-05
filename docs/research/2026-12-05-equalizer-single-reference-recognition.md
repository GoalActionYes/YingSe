# 知道编辑类型即可重放四组正例，单图识别仍失败

把复印室和客厅的四张 RAW、各三种编辑状态整组留作开发测试。以另三张实拍照片上的作者前后图学习两个实际调色的重放映射。推理识别只读取单张参考成片，比较普通色彩分布和附加邻域色度变化的两种输入。两臂都把十二张参考判为草叶设置，四张未编辑参考全部误触发。使用同一个外部重放映射，若给定正确的编辑类型，客厅的四个跨场景草叶方向全部通过。此诊断**没有读取测试参考的编辑前图来拟合或渲染**。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-single-reference-recognition-protocol.md) · [实际成片对照](../../outputs/adaptive-reference-20261113/equalizer-single-reference-recognition-20261205-a/compare.png) · [跨场景已知配对基线](2026-12-05-equalizer-crossed-positive-coverage.md)

## 识别与渲染分别做到哪一步

| 检查 | 色彩分布 | 加入邻域色度变化 | 给定正确编辑类型 |
| --- | ---: | ---: | ---: |
| 12 张参考识别正确 | 4／12 | 4／12 | 离线对照 |
| 未编辑参考误开草叶 | 4／4 | 4／4 | 0／4 |
| 草叶编辑可测的八个方向联合通过 | 0／8 | 0／8 | 4／8 |
| 复印室 ← 客厅草叶方向联合通过 | 0／4 | 0／4 | 0／4 |
| 客厅 ← 复印室草叶方向联合通过 | 0／4 | 0／4 | 4／4 |

两种识别都将参考判为草叶。草叶和未编辑参考被判为同一项，两个出片一样，因此参考开关差为零。 [未编辑参考误触发的对照](../../outputs/adaptive-reference-20261113/equalizer-single-reference-recognition-20261205-a/false-trigger-comparison.png)给定正确类别后，客厅两档的应改色区分别达到 **82.4%、78.7%** 的预期幅度，应保色区误差为约 **0.45、0.48 RGB8**。单张参考成片若能提供可靠的操作识别，既有的外部学习映射在这四组上已有有效的重放能力。复印室作为目标仍达不到全面通过，说明识别只是这批客厅正例的主要缺口。

草叶重放在三张学习参考的留格误差为 4.95、0.40、0.58 RGB8，其中一张超过 3。雪地设置三个参考校准均通过。前者说明四组客厅正例不能被包装为通用映射已验收。旧雪地设置下客厅的预期改色像素不足，保色通过也不能计入风格通过。本轮评估的是**已知操作闭集**，现有软件继续用原算法。 [区域结果、全部分类与回执](2026-12-05-equalizer-single-reference-recognition-evidence.json)

## 接续依据

停止把固定颜色直方图或这个局部邻域读出作为自动触发条件。已知类型就能重放的成片为下一轮提供了两个固定对象：在同一目标上先看识别究竟有没有识别出参考开关，再用冻结映射验证有没有保住效果。若继续学习识别，特征训练素材需要同时覆盖真实换灯、关闭态与有意编辑，且按原始场景留出。标准仍包括无误触发和准确出片。现有四组可重放正例、复印室失败例和客厅雪地保色负例应同时保留。普通陌生编辑的泛化、独立人评及视频均待验证。

## 本机复现

从项目根目录沿用[原作者对照的依赖](2026-12-05-darktable-author-color-equalizer.md)和[已有的两套真实换灯档案](2026-12-05-equalizer-crossed-positive-coverage.md)。训练、识别和出片均在本机完成。正反序 CPU 试跑分别为 40.95、37.03 秒。73 张 PNG 和主报告哈希一致，另从实际输出复算 24 项分类决策、612 项 RGB8 区域误差和 144 项投影。四项既有工作台测试通过。照片及完整生成结果留本机，Git 只保存脚本和小型数值证据。

~~~powershell
$r = 'experimental/adaptive-reference-20261113'
$b = 'outputs/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_equalizer_single_reference_recognition.py" $b "$b/equalizer-single-reference-recognition-replay-a"
& $py -X utf8 "$r/probe_equalizer_single_reference_recognition.py" $b "$b/equalizer-single-reference-recognition-replay-b" --reverse
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
