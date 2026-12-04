# 两名真人的五档实拍未补到匹配的肤色对照

同机位两名真人的十张原件已保留五档灯光。此前专项只核验冷灯和高档混光，这轮用全部双向灯档与两张固定冷暖表比较。两名真人 **80 个灯档与配方组合、160 项双颊区域比较，联合过线为零**。同批白幕有 6 项区域过线，其中 1 项所在档对通过画面和双颊的位置检查。白幕与脸在同一灯档下收到的颜色变化不同。 [事前协议](../../experimental/adaptive-reference-20261113/gros-complete-lamp-screen-protocol.md) · [区域、文件和复算记录](2026-12-05-gros-complete-lamp-screen-evidence.json)

| 双颊区域条件 | 第 2 包 | 第 4 包 |
| --- | ---: | ---: |
| 四态覆盖达到 80% | 80／80 | 80／80 |
| 换灯和编辑均有至少 3 RGB8 的变化 | 48／80 | 52／80 |
| 方向余弦至少 0.90 | 3／80 | 4／80 |
| 编辑与实拍幅度比为 75%–125% | 0／80 | 1／80 |
| 全部区域条件通过 | 0／80 | 0／80 |

第 4 包从暖灯到中档的左脸颊是唯一幅度过线项。换灯的 RGB8 中位变化是 [−1, +12, +14]，固定暖调是 [+13, −1, −5]。幅度比为 75.6%，方向余弦为 −0.368。第 2 包的冷灯到暖灯在右白幕过线，实拍变化 [+12, 0, −10]，后期变化 [+10, +2, −11]，方向余弦为 0.982，幅度比为 96.0%。这组全图和双颊位置检查通过，双颊颜色仍无联合匹配。 [原灯档及拍摄设置](2026-11-24-gros-mixed-light-intensity.md) · [作者的灯档和相机说明](https://www.mdpi.com/2306-5729/4/1/26#sec3-data-04-00026)

原始 JPEG 使用同一个相机型号、曝光模式和白平衡模式，光圈 f/2.8、ISO 800、1/800 秒。模式相同不能确定机内增益。分析用同一套 sRGB 解码及直接缩至 768 × 512 的固定矩形。区域比较在两帧各自取通道中位数，再计算差值。全图加双颊的位置检查在 20 个不同的无向灯档对里通过 1 个。分开计算的逐像素方向和幅度也没有取得脸颊过线。已用的两人来自同一采集来源。

按原规则，此轮没有样例进入工作台出片或训练。保留白幕匹配和现有真人的换灯干扰作为开发回归。继续补真人材料时，先在固定机位控制脸上的真实换灯方向和幅度，并另记录一块浅色材料，避免只核对幕布就扩大拍摄。室内已有 Kingston 正控，可承担背景部分的压力比较。 [室内实拍匹配](2026-12-05-mit-complete-lamp-screen.md) · [真人样例准入和试拍条件](2026-12-03-opposed-capture-edit-admission.md)

## 复验

两遍本机运行分别为 9.64 和 9.10 秒。两份 JSON 逐字节相同。以独立解码核对十张源 JPEG 的字节数、CRC 和 SHA-256，复算 640 项区域、灯档和比较方式的组合。既有工作台的四项测试通过。本机执行回执中的协议哈希按原 CRLF 字节记录，Git 检出会使用 LF。

沿用[旧人像冷暖对照的研究依赖](2026-12-03-gros-mixed-light-look-match.md#复验)，使用本机冻结原件和已核验的 OpenStill 色表。每遍指定一个新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_gros_complete_lamp_screen.py" $b "$b/gros-complete-lamp-repro-a"
& $py -X utf8 "$r/probe_gros_complete_lamp_screen.py" $b "$b/gros-complete-lamp-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~
