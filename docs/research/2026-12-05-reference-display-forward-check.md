# 参考码值回放更准，跨场景颜色仍未达标

在同一 AgX 显示流程下，将原来的 8 位参考近邻估计经正向显示复核，并修正不能回到原码值的工作颜色。在校准色表的插值模型中，两张参考中能回到原码值区间的样本从 **28.9% 和 32.0%** 提高到 **98.2% 和 96.6%**。使用 darktable 实际重新显影，逐像素三码相符率分别从 28.3% 和 32.6% 升到 50.0% 和 53.0%。跨场景的日落整图误差只由 5.70 降至 5.67 RGB8，人像脸部误差从 5.67 增至 5.76。两个目标均未通过原门槛。 [事前协议](../../experimental/adaptive-reference-20261113/reference-display-forward-check-protocol.md) · [数值和版本身份](2026-12-05-reference-display-forward-check-evidence.json)

## 这轮查的是哪一层

此前，直接使用参考的编辑前后工作颜色能重放大部分风格。把参考换成同样内容的 8 位显示图后，逆向寻找最像的几个色表样本会使目标画质下降。提高到 16 位有部分帮助。这次仍给出编辑前后的参考，保留原近邻初值、后续编辑差估计和两张目标的显示流程，唯一变化是让估计的工作颜色先接受正向显示核验。只在颜色按同一套已校准显影流程无法回到其 8 位区间时做修正。16 位数据只用于校准显影器，参考仍为 8 位图。目标编辑成片只用于评分。 [工作数据对照](2026-12-05-native-balance-transfer.md) · [8 位逆向对照](2026-12-05-display-reference-inverse.md) · [16 位对照](2026-12-05-display-reference-depth.md)

## 从参考回放到实际目标出片

| 测区 | 工作数据 | 原 8 位近邻 | 16 位近邻 | 本轮 8 位正向修正 |
| --- | ---: | ---: | ---: | ---: |
| 日落整图，RGB8 误差 | 0.96 | 5.70 | 3.63 | 5.67 |
| 日落亮中性色，RGB8 误差 | 0.22 | 0.39 | 0.38 | 0.24 |
| 日落整图，风格幅度 | 90.7% | 25.0% | 57.4% | 32.8% |
| 室内人像整图，RGB8 误差 | 1.02 | 1.65 | 1.57 | 1.63 |
| 室内人像脸部，RGB8 误差 | 3.004 | 5.67 | 5.30 | 5.76 |
| 室内人像亮中性色，RGB8 误差 | 0.21 | 0.27 | 0.13 | 0.13 |

风格幅度表示实际颜色变化沿预期变化方向的比例。联合门槛仍为可测区域误差不超过 3 RGB8、可测风格幅度为 75%–125%。本轮浅色区较准确。日落树林本应只略有变暖，实际变成明显的黄绿色。室内人像的衣服与脸部细节仍有偏差。参考工作空间的编辑差中，两条色度分量误差反而增大。 [本机同列成片](../../outputs/adaptive-reference-20261113/reference-display-forward-check-20261205-a/compare.png)

正向一致性只表明某个工作颜色可以产生所见参考码值。现有结果支持停止以回放码值为唯一依据来修正这套逆估计。后续要推进普通单张参考，需要提供能区别拍摄底色和有意修改的新信息，或从实际成片验证可用的风格约定。两张参考及已知显示流程属于离线诊断条件。软件并未因此新增色彩能力，正式独立照片、真人评价和视频继续沿用原要求。

## 核验和复现

复用已核对的 darktable 5.6.2、同一校准色表和已归档输入。报告、对照图、两张目标成片在正反两遍间逐文件一致。两遍分别用时 48.89 秒、26.98 秒，包含归档检查、修正、目标显影和评分。另用落盘 PNG 复算四套输出的 20 项区域误差和可测风格幅度。另用原显影器渲染四份固定取样工作颜色，完整保留两种参考的改前和改后结果。校准插值的一致率高于原工具的实际一致率，须按各自结果解释。原工具取样平均误差从 0.395 和 0.416 降到 0.235 和 0.242 RGB8。原工作台四项测试通过，媒体与浮点数据留本机。 [前轮工具身份](2026-12-05-native-balance-transfer.md#复现)

~~~powershell
$b='Q:/outputs/adaptive-reference-20261113'
$r='Q:/experimental/adaptive-reference-20261113'
$cli="$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
$env:PYTHONPATH="Q:/;$r;Q:/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;Q:/experimental/skin-protection-20261019/runtime/Lib/site-packages;$b/rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$py='Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_reference_display_forward_check.py" $b $cli "$b/reference-display-forward-check-repro-a"
& $py -X utf8 "$r/probe_reference_display_forward_check.py" $b $cli "$b/reference-display-forward-check-repro-b" --reverse
& $py -X utf8 "$r/verify_reference_display_forward_check.py" $b $cli "$b/reference-display-forward-native-repro"
& $py -X utf8 -m unittest discover -s $r -p 'test_warmth_development_workbench.py'
~~~
