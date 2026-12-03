# 单侧换滤色片和后期暖色的亮度变化不同

2026-12-03。把一侧蓝灯保持原样，另一侧由白灯换成红灯。将这次实拍变化与同款 `golden-hour` 后期比较，19 个布景／灯位方向中 18 个通过位置核对，**没有一项达到训练对照的原准入条件**。两种变化的主要差别之一是亮度。固定另一盏灯也没有让变化停在画面的一侧。 [事前协议](../../experimental/adaptive-reference-20261113/fau-single-filter-protocol.md)

## 对照来源和测量

起初把这套来源当成新档案。下载后用 SHA-256 确认它与 11 月 18 日已用档案完全相同。发布包为 42,311,680 字节，按目录有 58 组实验室双光状态和 20 组实景状态。每个状态有 16 位图像、预览、有效区域及计算的照明图。论文计算照明图时使用的独立单灯原件未随包发布。实验室目录仍有同一布景保留一盏蓝灯、另一盏在白和红之间切换的实际相机图。本轮因此控制一个灯位，补查此前同时对调蓝灯和红灯时不能隔离的变化。 [FAU 发布说明](https://www5.cs.fau.de/research/data/two-illuminant-dataset-with-computed-ground-truth/) · [论文第 VII 节](https://www5.informatik.uni-erlangen.de/Forschung/Publikationen/2014/Beigpour14-MEW.pdf#page=7) · [此前实拍对照](2026-11-18-fau-two-light.md)

固定两个方向 `w_b → r_b` 和 `b_w → b_r`，其中字母依次表示左、右灯位。10 个布景前缀提供 19 个可配对方向，`pmug` 缺右灯方向的 `b_w`。统一沿用两档曝光增益和 sRGB 编码，测量来自 452 × 260 的相机 RGB，保留相机色轴。每档灯光都制作同一张 `golden-hour` 表的 80% 后期成片，不逐布景挑参数。近中性色由基准帧的亮度和 RGB 通道差选出，属于近似的测量区域。没有使用照明真值图。 [已冻结的全局调色表](2026-11-30-global-warm-light-look-overlap.md)

| 变化例 | 换滤色片的 RGB 中位差 | 后期的 RGB 中位差 | 实拍与后期方向余弦 | 未换灯一侧的实拍变化 |
| --- | ---: | ---: | ---: | ---: |
| bmug 左灯 | (−5, −8, −9) | (+3, +1, −3) | 0.070 | 1.00 |
| bmug 右灯 | (−7, −11, −14) | (+5, +1, −5) | 0.176 | 8.33 |
| spdif 左灯 | (−3, −4, −4) | (+4, +1, −3) | −0.123 | 2.00 |

变化用 8 位色阶表示，末列为三个通道中位数变化的绝对值均值。18 个有效配准方向的同区 RGB 方向余弦均低于 0.90，最高约 0.20。把 RGB 中位差投影到编码亮度后，实拍变化为 −11.29 至 −1.00，后期为 +0.42 至 +1.42。9 个方向在未换灯一侧也有至少 3 个色阶的变化。事后仅为解释原因而扣除亮度分量，6 个方向的色度余弦达到 0.90，幅度仍不匹配。这些事后读数不用于改写准入结果。 [右灯样片](../../outputs/adaptive-reference-20261113/fau-single-filter-a/bmug-right/compare.png) · [左灯样片](../../outputs/adaptive-reference-20261113/fau-single-filter-a/spdif-left/compare.png)

## 决定和复核

结束用这组滤色片和固定调色表构成匹配监督的路线，无新增训练。下一批实拍优先在固定机位与相机设置下，用可调色温、可独立调光量的灯具。先恢复 A 档核对姿态，再从输出原图同时测脸颊与浅色材料的 RGB 变化。只要照度或另一侧颜色变化已明显地区分实拍与后期，这批样片就还不能用于训练模型分辨两种原因。本组是静物，只验证布光条件。跨场景肤色效果仍须通过真人及独立图片验收。 [现有真人采集与准入要求](2026-12-03-opposed-capture-edit-admission.md)

两遍按正反布景顺序运行。76 张条件图、19 张对照图和数值报告的哈希一致。从落盘图独立复算 18 个登记区的共同有效像素及通道中位差。作者原档、调色表和成片保留本机。 [逐组读数与文件指纹](2026-12-03-fau-single-filter-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OMP_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='2'
$file="$base/mimo-capture-intake-20261203/benchmark_mirf.tar.gz"
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_fau_single_filter.py $file "$base/openstill-look-intake-source" "$base/fau-single-filter-new"
~~~
