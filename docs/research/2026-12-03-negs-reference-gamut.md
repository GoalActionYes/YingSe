# 胶片配方色域能分开色块，不能触发人像迁移

已验证色表在固定曝光下能重放部分人像。本轮仅读参考成片本身，检查其 RGB 颜色能否排除两种胶片配方之一。标准色块两种均判对。三张人像的 Ektar 风格参考，在两种曝光和两种编码条件下全部未能选中 Ektar。六个实际目标出片均沿用 13 号，结束这个固定配方筛选规则。 [事前协议](../../experimental/adaptive-reference-20261113/negs-reference-gamut-protocol.md) · [实际回退成片](../../outputs/adaptive-reference-20261113/negs-reference-gamut-verified-a/comparison.png)

## 测量与结果

Portra 400 和 Ektar 100 分别使用已通过上一轮色块正对照的 33³ CUBE。每种表的全局凸包包含其三线性或四面体插值产生的所有颜色。计算参考像素到各边界平面的最大外侧距离。当距离超过 3 RGB8 的像素占比达到 1%，排除这一个配方。两个配方都能通过检查时记为歧义，两个都排除时记为域外。该判据给出保守的排除线索。凸包内的每个颜色并不都能由相应色表产生。只使用参考 RGB 做筛选，配方标签与目标真值用于统计和评分。

每种标准色块有 512 格。Portra 图在自身表之外 0 格，在 Ektar 表之外 10 格。Ektar 图对应为 0 格和 18 格。这里的「之外」均指超过 3 RGB8。实拍输入使用上轮已归一到 sRGB 的 JPEG 成片像素存为 PNG，再以 JPEG85、4:2:0 重编码做稳定性对照。

| 人像曝光与输入编码 | 正确选择 | 错选 | 歧义 | 两种均排除 |
| --- | ---: | ---: | ---: | ---: |
| 固定曝光，归一化 PNG | 3／6 | 0 | 3 | 0 |
| 固定曝光，JPEG85 | 1／6 | 0 | 1 | 4 |
| 匹配相机亮度，归一化 PNG | 2／6 | 0 | 4 | 0 |
| 匹配相机亮度，JPEG85 | 1／6 | 0 | 1 | 4 |

所有正确选择都是 Portra。Ektar 人像 12 个输入中的 8 个落在两表容差内，其余 4 个被两表排除。以固定曝光红背景人像为例，Ektar 在自身表外超过容差的像素由 0.48% 增至 2.78%，跨过了排除线。仅重编码便可能改变结论。三组拍摄来源的 24 个换灯和暖调对照全部排除两表。这 24 项包含同一拍摄的变体及重复编码。

保留六张实际目标输出并和归档 13 号出片逐像素比较，全部一致，目标迁移通过数为零。凸包可排除部分不同配方，对普通参考的覆盖和编码稳健性不足。对于额外的兼容配方或原样图，本轮也没有可用信息确认用户意图。该结果只覆盖这两份色表、三个人像源及三个已用换灯源，不能推到所有色域方法或其他配方。

## 验证与复现

EGM 复核后固定了色块 JPEG、色表、每张人像和三类评分区域的哈希。各方向预期成片由冻结的目标基准和目标风格图重新合成。三组闭集外资料按前轮已经转换的 sRGB 像素读取，实测 24 张均为无嵌入 ICC 的 RGB 文件。未测试广色域输入。有一遍初试已出片，报告写入时遇到 NumPy 布尔值编码错误。将像素数转为 Python 整数后重跑，没有改变阈值或归档照片。

最终两遍分别约 228 秒，反序复算的 9 份成片及报告逐件同哈希。另从落盘成片复核了 18 项区域结果。无新增照片、训练或产品接入。 [数值及哈希](2026-12-03-negs-reference-gamut-evidence.json)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$e;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe "$e/probe_negs_reference_gamut.py" $b "$b/negs-gamut-check"
& ./.tools/adaptive-env/Scripts/python.exe "$e/probe_negs_reference_gamut.py" $b "$b/negs-gamut-reverse-check" --reverse
~~~

需要已冻结的胶片配方和曝光对照，以及公开实拍的本机换灯归档，不能仅靠克隆仓库取得这些成片。原始照片、CUBE 和实际输出均留本机。 [胶片配方归档](2026-12-03-negs-recipe-support.md) · [换灯来源](2026-11-30-shared-warm-look-shading-bend.md)
