# 两个实拍场景建立了同区近似的暖灯与全局暖调对照

在三组已用实拍来源上，将 76 张固定全局调色表用于 6 个登记测区，共筛查 456 个测区与调色表组合。MIT 复印室左墙及 Gros 人像左白幕各找到合格对照。Beyond RGB 白蓝场没有匹配过线。13 号用普通双图出片时，三组都存在明显的目标原色偏移，统一把旧效果减半仍未达到本轮联合门槛。两组合格对照可用来继续查双图里是否有区分局部现场光和全局调色的线索。[事前协议](../../experimental/adaptive-reference-20261113/global-warm-light-look-overlap-protocol.md) · [数值与身份](2026-11-30-global-warm-light-look-overlap-evidence.json)

## 这轮测了什么

此前已有真实换灯和拟合全局染色的相似对照，也有人像换灯与固定 Film B 的四态交叉。本轮用一批独立制定的公开固定调色表，把全局编辑和实拍灯档放在同一登记测区，以方向和幅度同时准入。每个参考有两个实际拍摄状态，各自做关、开两个状态。输出时，每次只给 13 号一个普通参考状态和同一张不同内容目标图。表身份、灯档与预期目标成片留在离线侧。各输入的来源及原像素身份从既有回执验证。[此前白蓝场试验](2026-11-20-beyond-rgb-matched-cast.md) · [此前 Gros 全图拟合](2026-11-21-gros-lamp-edit-near-match.md) · [固定表来源](2026-11-30-openstill-look-supervision-intake.md)

| 来源及参考测区 | 选择的表 | 实拍 RGB8 变化 | 后期 RGB8 变化 | 方向余弦 | 幅度比 | 四态覆盖 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| MIT 复印室左墙 | autumn | [15, −1, −10] | [13, −2, −6] | 0.985 | 0.801 | 90.5% |
| Gros 人像左白幕 | golden-hour-skin | [6, 1, −3] | [6, 2, −3] | 0.990 | 1.032 | 100% |
| Beyond RGB 右下白背景 | warmer，预定补充对照 | [10, −1, −15] | [6, 1, −3] | 0.849 | 0.376 | 68.1% |

RGB 变化是共同有效像素的逐通道中位差。原阈值要求方向至少 0.90、幅度比 0.75–1.25、四态有效覆盖至少 80%。Beyond RGB 测区沿用旧回执中名为 `wall_left` 的右下白背景矩形。Gros 的两张真拍照还有照度、自动白平衡和可能的人物位移，准入只看固定白幕，以显示域实拍差为准。通过的两个测区在逐像素比较时，实拍差与编辑差仍分别相差 3.56 和 1.57 RGB8，图中其余位置和亮度也可能不同。[匹配阈值的原始用途](2026-11-29-warmth-light-sign-bound.md) · [Gros 拍摄登记](2026-11-20-gros-portrait-light-intake.md)

## 现有软件的实际出片

三张目标各有四张 13 号原尺寸输出，各自的同图对照逐像素保持。全局参考真值来自同一个表直接作用于目标原图。距离门槛之外又核对了目标是否确实可测，有效变化同时要求预期 MAE 大于 1 RGB8、红减蓝中位差为正。MIT 的两处目标墙面和 Gros 的白幕与双颊都具备这样的变化。

| 目标测区 | 13 号关态偏色，两档 | 13 号风格幅度，两档 | 减半后风格幅度，两档 |
| --- | --- | --- | --- |
| MIT 客厅左墙 | 12.83／15.68 RGB8 | 35%／46% | 18%／23% |
| Gros 另一人物的左白幕 | 10.48／7.94 RGB8 | 50%／27% | 24%／14% |
| Gros 同一目标的右脸颊 | 9.63／4.86 RGB8 | 103%／103% | 51%／51% |

右脸颊的实际暖调响应接近期望，同时伴随超过 3 RGB8 的未编辑关态偏色和约 9.75／9.92 RGB8 的跨灯差。MIT 客厅左墙则兼有明显偏色和风格不足。MIT 统一减弱后的两档开态差从 4.99 降到 2.51 RGB8，暖调响应也同步下落。偏色和跨灯差都是绝对误差，读数说明对参考拍摄条件的敏感度。方向与风格幅度另用有符号开关差评分。[MIT 实际对照](../../outputs/adaptive-reference-20261113/global-warm-light-look-overlap-a/analysis/mit/comparison.png) · [Gros 实际对照](../../outputs/adaptive-reference-20261113/global-warm-light-look-overlap-a/analysis/gros/comparison.png) · [Beyond RGB 反例](../../outputs/adaptive-reference-20261113/global-warm-light-look-overlap-a/analysis/beyond_rgb/comparison.png)

两种输出的相对响应门槛均为 0／3 个组合。EGM 复核补查绝对端点，13 号开态在 28 个测区灯档中 0 个达到 3 RGB8。减半后 3 个达到，仍无组合完整通过。相对响应和绝对成片误差分开保留，供后续判断。

## 接续依据

各来源按最佳实拍匹配选出的表不同，会把来源差异与表差异一起带进跨来源比较。本轮的全部筛选记录还显示同一张 `golden-hour` 在 MIT 左墙与 Gros 右白幕都通过，方向分别为 0.953、0.987，幅度比分别为 0.831、1.009。Beyond RGB 在这张表上的方向为 0.992，幅度比 0.732，仍低于原线。后续先用这张共同表交叉两组来源，冻结普通两图可读的信号及判断条件，以物理换灯和开关编辑分别验证。可见信号能复验后再投入训练。独立评估应按原始拍摄来源分组并留出配方族，现有三组留作开发。没有产生正式候选或启动训练。

## 复现和核验

两遍机器用时 86.67 和 86.95 秒，48 张 PNG 与 3 份 JSON 逐字节一致，工作台临时状态不计。独立从落盘图重读参考、目标和成片，对调色表用另一种插值重算 9,006 个像素，并重算 336 项输出指标以及两个入选测区的匹配数值。现有四项工作台评分测试通过。源码、事前协议、报告与小型数值摘要可提交，真实照片、其他全部筛选行及生成图留本机。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$env:NO_PROXY = '127.0.0.1,localhost'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_global_warm_light_look_overlap.py $base "$base/openstill-look-intake-source" "$base/global-warm-light-look-overlap-new"
~~~

输出目录的 `admission.json` 保留所有筛选分项，`exports.json` 先于离线目标真值计算写入，`results.json` 保存全部测区的成片和评分身份。
