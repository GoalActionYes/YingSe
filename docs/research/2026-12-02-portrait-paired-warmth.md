# 配对重放保住两张人像的轻暖色，受控组合未过线

在同一位作者的一次白平衡编辑上，用参考前后的差异重放暖调，两张跨内容人像均通过本轮方向与亮度检查。在登记的六个受控组合中，配对重放、原 13 号和统一减弱 13 号均为 0／6 完整通过。结束本轮固定 RGB 增益和配对准入组合。 [方向与继续条件](2026-12-02-portrait-direction-reassessment.md) · [事前协议](../../experimental/adaptive-reference-20261113/portrait-paired-warmth-protocol.md) · [逐案摘要](2026-12-02-portrait-paired-warmth-evidence.json)

## 真实作者轻暖色

固定 80% 强度、默认手动参数与原尺寸。对比 13 号实际导出、减半可见改变量、由参考显影对拟合的重放。真实参考从白窗框取样改为略偏蓝的灰墙取样，参考亮度中位差约 +0.07 RGB8。两张目标共享这一次作者编辑。以下亮度差是暖版与各自原始目标的平均绝对差，暖色是配对暖版减配对基准的 R−B 平均变化。作者没有提供这两张目标的预期成片。 [既有作者来源与成片](2026-12-01-portrait-white-balance-choice.md)

| 目标区域 | 13 号亮度差 | 13 号减弱亮度差 | 配对亮度差 | 配对暖色变化 |
| --- | ---: | ---: | ---: | ---: |
| Gros 右颊 | 30.31 | 15.12 | 0.26 | +3.61 |
| Gros 右白幕 | 73.35 | 36.49 | 0.51 | +7.00 |
| Linus 脸颊 | 24.73 | 12.30 | 0.31 | +4.33 |

所有数字以 RGB8 码值计。三种成片在这两张图的暖版均未新增通道触及 255 的像素。配对端共同有效的脸颊和浅幕在归一化线性红蓝份额上也同向增暖。原 13 号的三个脸颊本来已随作者参考变暖，这项比较观察到的主要收益是保住了暖调时的目标亮度。 [Gros 本机并排图](../../outputs/adaptive-reference-20261113/portrait-paired-warmth-a/authored/gros/comparison.png) · [Linus 本机并排图](../../outputs/adaptive-reference-20261113/portrait-paired-warmth-a/authored/linus/comparison.png)

## 为什么六组受控组合都没过线

- 供图 01 的两案共同有效像素为 46.06%，低于 50%。供图 02 的两案是已知同一原片的数字调色，仍被亮度相位配准测得约 0.50058 像素偏移，略超 0.5。保留这两种拒绝反例。
- 供图 03 的两案通过配对准入。参考留出块拟合误差为 0.86 RGB8，五个目标区的响应投影也在 99.47%–110.97% 之间。目标暖色成片的最坏区域误差仍为 7.20 和 6.27 RGB8，高于 3。历史受控编辑在逐像素调整通道后按该像素的亮度归一。固定 RGB 增益能够拟合当前参考，但应用到颜色结构不同的人像后，难以重现同一个编辑。靠放宽配准最多让部分输入通过，已经准入的两案仍有成片退化。 [供图 03 本机成片](../../outputs/adaptive-reference-20261113/portrait-paired-warmth-a/controlled/01-from-03/comparison.png) · [原受控算法及目标预期](2026-11-20-gros-declared-edit.md)
- 六个恒等对逐像素保住目标，六个明显错配逐像素回退到对应 13 号。六次人像暖灯重拍（实际三个供图者）均被几何检查拒绝，回退的普通 13 号成片相对目标仍有 5.72–12.51 RGB8 的全图误差。两组手机无人相邻曝光通过几何检查，红蓝份额变化分别为 +0.00092 和 −0.00127，均低于暖调准入线。这里只测了这两组相机变化，没有为相似重拍建立通用鉴别能力。 [手机核验范围与结果摘要](2026-12-02-portrait-paired-warmth-evidence.json)

这轮保留适用范围内的真实轻暖证据及出片，固定配对估计停止。明暗误判仍是普通两图成片的问题。继续普通两图路线时，需要事先登记独立于这套配对的新证据，并要求同一次普通出片同时保住有意暖色、限制额外明暗与中性色退化。当前还没有彩色产品候选，独立画质、真人评价及完整视频验收继续沿用原门槛。

## 复现

首两次预检缺少图像依赖的导入路径。复用已安装的 OpenCV 与 Colour Science 路径后完成两次正式运行，分别用时约 20.59 和 20.34 秒。87 个文件逐字节一致。独立核验约 10.35 秒，从落盘结果重算暖色、明暗、裁切、受控响应和恒等、错配检查。EGM 在出片前明确了原尺寸输出、绝对误差门槛和实拍重拍的独立计分。全部照片、模型及图像输出留本机。

需要现有本机目录 `portrait-white-balance-choice-a`、`portrait-white-balance-choice-source`、`gros-portrait-light-transfer-v1`、`phone-exposure-bracket-a` 及作者对照先前登记的测区依赖。脚本按既有清单校验并读取这些归档。手机只读原先固定的两组预览及清单，手机输出不计入受控正例。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$a = "$base/portrait-paired-warmth-replay-a"
$b = "$base/portrait-paired-warmth-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_paired_warmth.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_portrait_paired_warmth.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_portrait_paired_warmth.py $base $a $b
~~~
