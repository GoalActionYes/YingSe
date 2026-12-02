# 只按参考脸部取色，未能修复真实人像的暖调迁移

从普通两张图片自动定位脸部，用参考脸部色度改变目标脸，保留 13 号的明暗及脸外画面。Mairi 的暖调得到保留，两处浅幕保持原版。Tim 的实际三处脸颊却进一步偏离暖调方向。真实换灯与同档数字暖色组成的三个开发组仍为 0／3，且出现四处明显的脸颊误差退化。停止固定脸部色度替换。 [事前协议](../../experimental/adaptive-reference-20261113/face-conditioned-chroma-protocol.md) · [此前作者区域拆分](2026-12-02-author-face-response.md)

## 普通两图的实际成片

每次只读取一张参考和一张目标。用已有 MediaPipe 脸部皮肤概率决定参考取样和目标合成位置，参考亮度统计及目标条件直接复用原版。冻结同一 13 号检查点、80% 强度及默认微调。对照包括同模型原出片和将其可见变化减半。相较旧分区直方图，此次全图目标条件和参考亮度都保留。相较早期灰化，此次参考脸外没有填入中性色。目的是检验从单张图取脸部色度能否复现上一轮用两张作者版本拆出的脸部响应。 [早期分区统计](2026-11-15-region-histogram.md) · [早期灰化](2026-11-20-reference-skin-chroma-isolation.md)

| 作者对照与目标测区 | 13 号 | 统一减半 | 只用参考脸部色度 |
| --- | ---: | ---: | ---: |
| Tim → Gros 左颊 | −0.007 | +0.002 | −0.063 |
| Tim → Gros 右颊 | −0.018 | −0.005 | −0.079 |
| Tim → Linus 脸颊 | −0.002 | +0.002 | −0.058 |
| Mairi → Gros 左颊 | +0.082 | +0.038 | +0.106 |
| Mairi → Gros 右颊 | +0.088 | +0.040 | +0.116 |
| Mairi → Linus 脸颊 | +0.077 | +0.037 | +0.105 |

数值是换参考后，区域共同未裁切像素的线性红蓝比对数中位差。两个作者对照的参考脸部实测变化均为正。候选两侧浅幕相对旧版逐像素相同；同图、两张无人参考以及无人目标也逐像素通过回退。20 张实际启用脸部条件的出片中，最大编码亮度差为 0.4998 RGB8，自动权重为零处逐像素沿用基线。Tim 的失败由此不能解释为程序误改了浅幕或编码亮度。直接使用脸部绝对色度统计，仍会漏掉同一次拍摄的编辑增量。 [Tim 面板](../../outputs/adaptive-reference-20261113/face-conditioned-chroma-final-a/comparison/tim-gros.png) · [Mairi 面板](../../outputs/adaptive-reference-20261113/face-conditioned-chroma-final-a/comparison/mairi-gros.png)

## 锁定原 13 号明暗和脸外的限制

三组真实冷暖灯各有一个同档受控数字暖色。原 13 号、统一减半、脸部条件均无完整通过组。脸部条件丢掉四项旧已通过的分项。Gros 4 暖灯作为参考时，目标脸颊的未编辑误差由 9.42 升到 18.01 RGB8，编辑开态从 9.06 升到 17.93 RGB8。Gros 2 暖灯的两态也满足明显退化条件。 [Gros 4 暖灯反例](../../outputs/adaptive-reference-20261113/face-conditioned-chroma-final-a/gros4-warm/linus/off/face.png)

进一步用不可变像素和亮度约束计算整图 RGB8 误差下界。权重为零的位置无法降低原版 RGB 误差。可改位置即使采用任意颜色，固定亮度带来的误差最多只允许少 0.5 码值。亮度的最大通道系数为 0.7152，因此可移动位置的最低三通道绝对误差和至少为超出的亮度误差除以 0.7152。两部分相加再按全图通道数平均。12 个状态的下界为 **13.83–18.49 RGB8**，全部高于既有 **3 RGB8** 的终点线。这个下界适用于本轮自动掩膜及冻结范围，也适用于用另一种脸部取色替换本轮直方图时的同样约束。

分别放开约束时，单独保持脸外像素已使误差至少为 13.63–17.51 RGB8。即使允许改脸外颜色，仅锁定原 13 号的整图亮度，下界仍为 4.98–8.33 RGB8。两项约束各自足以阻止这批状态过线，下一版需要同时重新估计目标明暗和脸外的参考影响。

下一轮应先检查能否从普通输入重建更合适的整体明暗与浅色区域底色，再判断保留什么样的局部颜色条件。若只换脸部权重，仍会受同一整图误差下界限制。真实作者正例与 Tim 的脸部反例继续保留。当前工作仍是开发原型，稳定版、独立图片、真人评价、完整视频和产品 PR 仍按原验收要求处理。

## 复现

先在本机已有环境里核对冻结模型与 MediaPipe 运行包，按下列调用输出到新目录。首遍出片后，汇总变量与逐项判定同名导致报告写出前退出。修正变量后从头复跑，规则、输入及渲染保持一致。所有照片、掩膜和生成成片留本机。 [小型数值回执](2026-12-02-face-conditioned-chroma-evidence.json)

两遍正式运行用时 92.84 和 90.76 秒，81 个文件逐字节一致。从落盘图重算 24 组基线与候选的亮度差并核对零权重像素，三个目标的自动权重重算后逐值一致。另按三个通道系数独立复算 12 项误差下界，候选的实测误差均未低于下界。EGM 复核要求明确同组胜负、逐项退化和不同回退路径，并在保留实际成片的前提下量化锁亮约束。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$a="$base/face-conditioned-chroma-final-a"
$b="$base/face-conditioned-chroma-final-b"
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_face_conditioned_chroma.py'
& $python $script $base $a
& $python $script $base $b
& $python $script $base $a --repeat $b
~~~
