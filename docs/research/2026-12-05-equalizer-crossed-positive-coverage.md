# 参考的改色范围覆盖目标时，四个真实跨场景方向可以重放

雪地作者设置在上一轮客厅实拍里几乎没有可测的编辑。本轮改用同批作者资料中编辑更强的草叶设置，对原样保留的两间房、四份两档实拍 RAW 开关同一个编辑模块。四张照片在 80% 强度下分别有 231,188、21,248、4,174、5,415 个应改色像素。四张关闭态与前轮雪地设置逐字节一致。八个跨房间方向均具有双侧可测编辑，现有 13 号的普通双图仍为 **0／8**。离线提供参考原片时，复印室作参考调客厅的四个方向全部通过，反向四个均未通过。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-crossed-positive-coverage-protocol.md) · [原生开关与换灯](../../outputs/adaptive-reference-20261113/equalizer-grass-crossed-workbench-20261205/native-four-states.png) · [两臂实际成片](../../outputs/adaptive-reference-20261113/equalizer-grass-crossed-workbench-20261205/compare.png)

## 覆盖和风格在两方向怎样变化

| 目标 ← 参考房间 | 实际应改色像素 | 单灯参考覆盖范围 | 双灯参考覆盖 | 双灯重放风格幅度 | 双灯完整通过 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 客厅 0 ← 复印室 | 4,174 | 99.76%–99.93% | 99.93% | 90.81% | 2／2 |
| 客厅 4 ← 复印室 | 5,415 | 99.58%–99.93% | 99.93% | 90.57% | 2／2 |
| 复印室 0 ← 客厅 | 231,188 | 1.15%–1.97% | 2.00% | 59.21% | 0／2 |
| 复印室 4 ← 客厅 | 21,248 | 42.14%–47.95% | 49.18% | 47.59% | 0／2 |

覆盖比例逐目标像素计算。供体训练格中须有一个自身预期变化至少 3 RGB8 的样本，且该样本的原始 RGB 欧氏距离至多 12。该覆盖使用作者开关和目标真值，离线才有。它用于解释实际成片，不能作为正常两图的自动准入。已有 13 号和离线方法继续分别评分。 [数值与覆盖复算](2026-12-05-equalizer-crossed-positive-coverage-evidence.json)

客厅 0 ← 复印室 0 对照中，普通 13 号的保色误差为 9.99 RGB8，双灯离线重放降为 0.48，应改色区重放误差为 2.22，风格达到 90.81%。在反方向的复印室 4，双灯虽然补到近一半颜色，相近颜色范围内的响应也只有 **44.63%**，低于 75% 门槛，说明看到近色没有保证拟合出正确变化。对复印室 0，双灯仅覆盖 2%，但整体响应为 59.21%。未覆盖处仍会受到连续映射影响，覆盖比例不能解释全部响应。

单灯的四个客厅方向已经通过，双灯同样通过这四个，未增加联合通过数。两灯档加在一起有时增加了被观察到的颜色，但没有修复复印室方向的风格不足。所有离线拟合均通过供体留格，最高误差约 0.94 RGB8，无普通版回退。正例证明这一批实际编辑可以在另一场真实拍摄复现，前提是拿到了参考前图并且有效颜色有足够覆盖。它给下一步提供了具体基准：普通两图的方向判定必须优先在这四个正例上接近已知重放，同时保住雪地设置时客厅几乎不该改色的四个负例。双灯配对拟合阶段在此结束。

## 核验和复现

八张原生显影正反序逐字节一致，两遍用时 72.06 和 72.33 秒。工作台正常导出 16 张，4 张同图逐像素保持，32 张离线图均从落盘图复核。独立复算 432 项区域读数和 160 项投影。草叶、雪地两套覆盖报告正反序一致，另用逐样本直接距离核对 1,104 个取样判断。既有评分工作台 4 项测试通过。素材均用于开发，未进入独立人评和视频，现有产品未改。

沿用[原生显影的 ASCII 路径与运行环境](2026-12-05-equalizer-crossed-capture.md#本机复现)。覆盖脚本沿用已归档的雪地开发目录，也可通过命令参数指定新的输入目录。产品使用的普通两张图没有附加参数，离线配对分支没有接入产品。 [MIT RAW 发布](https://projects.csail.mit.edu/illumination/) · [草叶作者设置](https://darktable.info/dunkelkammer/beispiele/beispiel-fuer-einen-farbauflicht/)

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$job = "$r/probe_equalizer_crossed_capture.py"
& $py -X utf8 $job native $b $cli "$b/equalizer-grass-crossed-native-repro-a" --author grass
& $py -X utf8 $job native $b $cli "$b/equalizer-grass-crossed-native-repro-b" --author grass --reverse
& $py -X utf8 $job compare "$b/equalizer-grass-crossed-native-repro-a" "$b/equalizer-grass-crossed-workbench-repro"
& $py -X utf8 "$r/audit_equalizer_edit_coverage.py" $b "$b/equalizer-grass-crossed-coverage-repro.json" --grass-native equalizer-grass-crossed-native-repro-a --grass-workbench equalizer-grass-crossed-workbench-repro
~~~
