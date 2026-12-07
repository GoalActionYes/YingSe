# 全局对比度跨场景重放验证

同一款调色软件把两张照片的对比度都从 0 调到 +30，近景人像的脸被提亮，逆光合照的脸被压暗。映色按目标画面的平均亮度移动曲线后，两个方向更接近原生结果，整图误差都降至 2.5 RGB8 以下。两张照片的脸部及合照白礼服仍有测区超线，本轮 0／2 通过，保留离线验证。 [原生答案与四种成片](../../outputs/adaptive-reference-20261113/native-contrast-pivot-20261207-122702-a/comparison.png)

## 对照方法

把已登记的婚礼合照和室外近景 RAW 用 RawTherapee 5.13 各显影两次。每张图的两次侧车只差一项 `Contrast=0`／`Contrast=30`。关闭自动曝光，使用相同缩放与 ICC 转换，保留长边 1024 的 sRGB 图。每张照片轮流当目标，另一张作参考。所有输出与目标原生对照都在相同的 80% 合成强度下比较。目标的原生开启图和测区只用于评分。 [事前协议](../../experimental/adaptive-reference-20261113/native-contrast-pivot-protocol.md) · [素材来源与测区](2026-12-04-playraw-shadows-highlights-pair.md)

对照包括 13 号的普通两图推理、已知前后图的三通道拟合、固定明暗曲线，以及移动曲线中心。后一项只改曲线中心，使用源图与目标图各自的输出亮度均值。RawTherapee 原生算法使用内部处理阶段的统计均值，现有输出均值只近似它。调整中心仍要求给出参考前后图，这次可以验证曲线跨照片的表现。 [RawTherapee 5.13 对比度曲线](https://github.com/RawTherapee/RawTherapee/blob/5.13/rtengine/curves.cc)

## 实际成片

| 目标及测区 | 普通两图误差 | 三通道重放误差 | 固定曲线误差 | 按目标调整中心后的误差 |
| --- | ---: | ---: | ---: | ---: |
| 近景人像，整图 | 9.48 | 8.91 | 8.65 | 2.47 |
| 近景人像，脸部 | 18.69 | 13.23 | 13.62 | 3.38 |
| 近景人像，灰发 | 14.08 | 17.51 | 16.65 | 1.74 |
| 婚礼合照，整图 | 15.25 | 13.94 | 8.34 | 2.43 |
| 婚礼合照，脸部 | 4.77 | 10.95 | 10.63 | 3.52 |
| 婚礼合照，浅墙 | 37.57 | 5.55 | 7.96 | 1.89 |
| 婚礼合照，白礼服 | 4.39 | 13.95 | 13.60 | 3.98 |

表内为相对目标原生答案的 RGB8 平均绝对差。近景脸部原生亮度中位数变化为 +14.27，固定曲线为 −3.14，移动中心后为 +12.49。合照脸部原生为 −9.21，固定曲线为 0.00，移动中心后为 −6.14。合照白礼服在移动中心后恢复压暗方向，但颜色变化幅度只达到原生变化投影的 56.3%，低于预定的 75% 下限。近景脸部的亮度误差已到 1.61，三通道平均误差仍是 3.38，超过每区 3 的上限。 [各测区、回执和文件哈希](2026-12-07-native-contrast-pivot-evidence.json)

两个目标都保住了关键明暗变化的方向。相比固定曲线，全区未出现超过 1 RGB8 的额外退化，新增通道端点的像素最多为 0.219%。但平均改善不足以覆盖人脸和礼服的失败。停止用导出图均值直接搬移曲线中心的固定方案。下一步要分别查清残差来自亮度幅度还是色度变化，再判断单张已调参考中有没有可观察的线索。现有结果未进入课程版，也未启用独立评估。

## 复现

两遍分别用 17.34 和 17.31 秒，包含本机显影、映色重放及写回执。15 个 PNG 文件及数值回执逐字节一致，涵盖统一后的 sRGB 输入、成片和并排图。原生显影 PNG 解码像素一致。另从保存画面独立复算 220 项测区数据，并核对 80% 合成。脚本也验证了同图保持，旧五列拼图的默认布局通过回归。原始照片和完整成片留在本机。

沿用[前次本机研究环境](2026-12-05-contentauth-real-edit.md#复现)，输出必须是新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;$b/reference-signed-parent-source/site;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$cli = "$b/rawtherapee-sky-pair-v1/runtime/RawTherapee_5.13_win64_x86_64_release/rawtherapee-cli.exe"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_native_contrast_pivot.py" $b $cli "$b/native-contrast-pivot-$stamp-a"
& $py -X utf8 "$r/probe_native_contrast_pivot.py" $b $cli "$b/native-contrast-pivot-$stamp-b" --reverse
~~~
