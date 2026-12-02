# 实测脸部反射谱可补充暖光与后期暖色的离线对照

米尼奥大学的一份实测人脸光谱数据，可以为算法增加一个受控反例。同一批去位置的脸部前景样本，在两档模拟暖光下产生的中位颜色变化与固定后期暖调接近。两档均通过事前方向和幅度门槛。亮度与中性色块仍有可测差异，是否能用这些差异从普通两张照片推断编辑意图，需要另行验证。[事前协议](../../experimental/adaptive-reference-20261113/uminho-spectral-warmth-protocol.md) · [汇总色块](../../outputs/adaptive-reference-20261113/uminho-spectral-warmth-20261203-a/swatches.png)

## 数据来源及使用范围

Gomes、Linhares 和 Nascimento 发布了 UMINHO-HSFD，共 29 份受控实验室测得的人脸反射谱，数据许可为 CC BY 4.0。按发布目录文件大小预先选最小的 `253_reflectance.mat`，76,914,295 字节。另外只下载 5,408 字节的 `README.txt` 和 64,392 字节的 `ref2sRGB.m` 供阅读。三份文件均与作者登记的 MD5 一致，转换脚本仅阅读。MAT 有 696×587 个位置，每个位置 33 个波段。剔除作者用零填充的 82,627 个背景位置及无效谱后，325,775 个位置合格，固定抽取 4,096 份。前景以皮肤为主，未逐样本标注肤色或脸区。只保存无空间坐标的汇总数值和由汇总颜色绘成的色块，不输出受试者图像或逐样本反射谱。[作者和许可](https://doi.org/10.6084/m9.figshare.c.7163569) · [原始数据版本](https://doi.org/10.6084/m9.figshare.25598670.v1) · [采集论文](https://doi.org/10.1177/00037028241279323)

## 暖光与后期差多少

固定 400–720 nm、10 nm 步长，用 Colour 的 CIE 1931 二度观察者和 D65、A 两种光谱积分。先把两个光源各自归一到理想白面 Y=1，再线性混合。表中 A 的百分比是这种白面 Y 归一后的混合权重。统一使用 0.8 曝光乘数、D65 显示空间和编码 sRGB。保留各档合法显示范围计数，取整前判断越界。选用二度观察者是为了固定 sRGB 比较流程，作者的示例使用另一套观察者。

后期臂在同一 D65 基准上应用固定 OpenStill `golden-hour` 色表。三线性插值结果先量化到 RGB8，再沿用映色编码 RGB 的 80% 强度合成。各档比较同一批过合法范围检查的样本。本轮 4,096 个样本在七档模拟及基准都有效。测色度时，从每个 RGB8 改变量扣除 BT.709 编码亮度分量，取三通道中位向量。幅度比为暖光向量范数除以后期向量范数。方向余弦和幅度门槛分别是至少 0.90 和 0.75–1.25。

| 模拟 A 权重 | 色度变化余弦 | 暖光／后期幅度比 | 暖光亮度变化 | 后期亮度变化 | 逐样本色度平均绝对差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15% | 0.958 | 0.791 | −0.02 | +2.33 | 1.84 |
| 20% | 0.965 | 1.036 | −0.10 | +2.33 | 1.77 |

亮度和色度差单位为 RGB8 码值。其余五档在方向上均接近，幅度未达门槛。40% 平谱中性色块在 20% 模拟暖光下为 `[164, 151, 142]`，固定后期下为 `[162, 155, 144]`。平谱色块是理论控制，并非照片中的白墙。肤色中位变化可相近，逐样本和中性色块仍可不同。这个结果适合筛查「只凭脸整体偏暖就复制暖调」的候选。普通图如果没有同场景基准，仍需证明能从输入本身读到区别。[既有换灯实拍](2026-11-30-global-warm-light-look-overlap.md) · [阶段交接](2026-12-03-portrait-delivery-handoff.md)

## 复现与限制

两遍分别用时 1.86 和 1.67 秒，报告和色块逐字节一致。另用逐波长取值、矩阵积分、手写 sRGB 编码及 SciPy 三线性插值复算七档与三个人工中性色块。新增的是一份公开光谱实测来源上的离线控制。实际换灯、不同场景作者前后、普通两图候选、独立图片和视频验收沿用原要求。[数值与哈希](2026-12-03-uminho-spectral-warmth-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$root='experimental/adaptive-reference-20261113'
$raw="$base/uminho-reflectance-source-20261203/253_reflectance.mat"
$a="$base/uminho-spectral-replay-a"
$b="$base/uminho-spectral-replay-b"
& $python "$root/probe_uminho_spectral_warmth.py" $raw "$base/openstill-look-intake-source" $a
& $python "$root/probe_uminho_spectral_warmth.py" $raw "$base/openstill-look-intake-source" $b
& $python "$root/verify_uminho_spectral_warmth.py" $raw "$base/openstill-look-intake-source" $a $b "$base/uminho-spectral-replay-check.json"
~~~
