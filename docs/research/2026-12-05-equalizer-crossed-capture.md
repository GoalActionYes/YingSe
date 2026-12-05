# 同一作者编辑跨真实灯档，客厅参考几乎未包含复印室需要的颜色变化

将已有雪地作者的同一色彩均衡器设置，用 darktable 5.6.2 应用到 MIT 两间房、各两档真实换灯的四份 RAW。每个 RAW 分别开关，只有编辑模块状态不同。普通 13 号在八个跨房间方向中无完整通过。复印室需要改变的颜色有足够像素测量，客厅基本只能测保色。已有参考前后图时，合并供体房间的两个灯档也未使任何可测风格方向过线。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-crossed-capture-protocol.md) · [原生四态](../../outputs/adaptive-reference-20261113/equalizer-crossed-capture-workbench-20261205/native-four-states.png) · [原生作者设置](2026-12-05-darktable-author-color-equalizer.md)

## 哪些颜色在真实灯档下仍该变

| 目标场景与灯档 | 编辑前后整图差，RGB8 | 应改色像素 | 应保色像素 |
| --- | ---: | ---: | ---: |
| 复印室 0 | 0.204 | 1,181 | 694,211 |
| 复印室 4 | 0.177 | 1,628 | 694,305 |
| 客厅 0 | 0.097 | 0 | 700,134 |
| 客厅 4 | 0.094 | 5 | 700,105 |

应改色、应保色分别指已知显影编辑在 80% 的预期输出上平均改变至少 3、至多 1 RGB8 的目标像素。复印室两档实拍关态的整图差为 18.17 RGB8，两档的应改色区仍共享 1,116 个像素。客厅两档之间的配准检查未过旧门槛，因此不由客厅跨灯的像素差推断局部作用范围。四个相同 RAW 的编辑开关均通过配准。新显影图均为 1,024 × 684，未取得沿用旧白墙框所需的几何依据，评分使用整图、按输入颜色计算的近中性色和浅色区、以及作者开关定义的保改色区。 [MIT 原始数据发布](https://projects.csail.mit.edu/illumination/) · [作者操作与原档](https://darktable.info/dunkelkammer/beispiele/beispiel-fuer-einen-farbauflicht/)

## 普通出片与两种离线重放

| 目标范围 | 普通 13 号 | 13 号减半 | 有当前参考灯档前后图 | 有两档参考前后图 |
| --- | ---: | ---: | ---: | ---: |
| 复印室四个有效风格方向 | 0／4 | 0／4 | 0／4 | 0／4 |
| 客厅四个保色检查 | 0／4 | 0／4 | 4／4 | 4／4 |
| 客厅有足够风格像素的方向 | 0 | 0 | 0 | 0 |

以复印室 4 取客厅 0 为例，13 号的应保色区误差为 28.69 RGB8，提供两档前后图后为 0.20，但应改色区仍只达到 0.73% 的预期幅度，误差 13.09 RGB8。复印室 0 的双灯投影为 0.21%。两臂的参考留格误差都低于 0.21 RGB8，且没有触发普通版回退。这个参考侧成绩在客厅里部分来自作者编辑本身很弱。多一个灯档给了更多同一成分的样本，仍未补到复印室所需的实际变化。 [全组现有软件和离线重放对照](../../outputs/adaptive-reference-20261113/equalizer-crossed-capture-workbench-20261205/compare.png)

该实验验证了一个材料准入条件。若要从这样的换灯矩阵估计跨场景编辑，供体和目标至少都要含可测的预期编辑变化，再检验两侧受影响颜色是否重叠。下一轮优先找两间都有足够同类颜色响应的真实灯档，保留客厅当前四个方向作为不应乱改的负例。本轮不据受控离线成绩更换普通双图的软件模型，独立画质、真人评价和视频保持待验。

## 本机复现

原生正序、反序各 110.94、104.59 秒，八张显影 PNG 和两份回执逐字节一致。13 号经正常入口导出 16 张普通成片及 4 张同图。回读核对这 20 张及 32 张离线图，复算 384 项区域值和 32 项有信号的投影，评分工作台 4 项测试通过。本轮普通工作台生成一次，独立回读复算全部评分。作者参数、RAW 和生成成片保留本机。 [录得的数值和哈希](2026-12-05-equalizer-crossed-capture-evidence.json)

使用[原作者对照的环境与 ASCII 路径设置](2026-12-05-darktable-author-color-equalizer.md)，以及[既有 MIT RAW](2026-12-03-target-lamp-crossed-look.md)。以空目录分别运行：

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$job = "$r/probe_equalizer_crossed_capture.py"
& $py -X utf8 $job native $b $cli "$b/equalizer-crossed-capture-native-repro-a"
& $py -X utf8 $job native $b $cli "$b/equalizer-crossed-capture-native-repro-b" --reverse
& $py -X utf8 $job compare "$b/equalizer-crossed-capture-native-repro-a" "$b/equalizer-crossed-capture-workbench-repro"
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
