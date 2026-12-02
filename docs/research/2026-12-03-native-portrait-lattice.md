# 原尺寸人像重放减少了浅色区误差，暖调脸部未过线

以同样的 8,192 个参考像素拟合旧三次颜色映射和局部颜色网格。已知调色重放的六张成片中，网格的浅色区 RGB8 平均绝对误差都更低。暖调仍未通过本轮联合门槛。首映人像脸部虽有略低的平均误差，风格响应从 76.7% 降到 74.0%，低于 75%。只有会展人像同时达到浅色区改善和整图、脸部及浅色区门槛。本轮保留网格结果作为离线证据。[事前协议](../../experimental/adaptive-reference-20261113/native-portrait-lattice-protocol.md) · [本机并排图](../../outputs/adaptive-reference-20261113/native-portrait-lattice-cache-20261203-a/compare.png)

## 固定同款调色后，浅色区和脸部的变化

三张 JPEG 来自首映、赛场和会展，按嵌入 ICC 或已登记的无 ICC 假定解码至 sRGB。每个目标留出整个拍摄来源，用另两张照片的原图及已知调色图拟合。同一张 OpenStill 配方标准输出由目标原图生成，且在候选文件保存后才写出评分用答案。所有照片按原尺寸出片，参考训练和留出各抽取每张 4,096 个像素。脸部及低饱和浅色区由长边 768 像素的目标原图缩图划定，再映射回原尺寸，仅用于离线评分。下表的差值是相对原尺寸已知调色成片的 RGB8 平均绝对误差。两臂采用相同的查表与 80% 强度合成流程。

| 配方与目标 | 浅色区 三次 → 网格 | 脸部 三次 → 网格 |
| --- | ---: | ---: |
| 暖调，首映 | 1.01 → 0.28 | 2.58 → 2.50 |
| 暖调，赛场 | 0.71 → 0.47 | 0.47 → 0.04 |
| 暖调，会展 | 0.63 → 0.05 | 0.70 → 0.09 |
| 提亮暗部，首映 | 0.86 → 0.07 | 2.41 → 1.51 |
| 提亮暗部，赛场 | 2.04 → 0.16 | 0.66 → 0.21 |
| 提亮暗部，会展 | 0.88 → 0.02 | 0.75 → 0.13 |

赛场暖调的浅色区仅改善 0.24 RGB8，未达事前设定的 0.5。首映暖调的浅色区改善 0.73，脸部则丢失通过项。三张提亮暗部全部达到本轮拟合重放门槛。区域的预期配方变化低于 1 RGB8 时只判断误差。浅色区误差降低尤其不能单独证明该区的风格变化肉眼可见。

这次固定输入和样本，直接比较两套拟合表达，包含网格大小及各自正则设定的影响。结果支持网格可改善这批已知配方的低饱和浅色区。它没有解决参考只给一张成片时应该迁移什么，也没有重建 LUTBench S024 的输入和输出。已用目标不用于独立评估。本轮配置不接入彩色软件，保留出片和失败项。

## 核验范围

首次运行在 193.8 秒时完成前五组，触发 180 秒预算停止，保留当时脚本和文件。优化只把同一目标反复出现的 RGB 值合并为一次查表。与首次的 20 张已生成成片逐字节一致。优化后两遍分别在 84.5 和 84.7 秒生成最后一个编码成片组。复算核对两遍文件、原尺寸及 36 个目标区域指标，参考留出指标及拟合对来源由出片脚本记录。恒等控制逐像素一致，统一线性调色控制最大通道误差为零。照片、成片和运行环境留本机。[数值摘要](2026-12-03-native-portrait-lattice-evidence.json)

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$root='experimental/adaptive-reference-20261113'
$first="$base/native-portrait-lattice-replay-a"
$second="$base/native-portrait-lattice-replay-b"
& $python "$root/probe_native_portrait_lattice.py" "$base/commons-authored-portrait-source-a" "$base/openstill-look-intake-source" $first
& $python "$root/probe_native_portrait_lattice.py" "$base/commons-authored-portrait-source-a" "$base/openstill-look-intake-source" $second
& $python "$root/verify_native_portrait_lattice.py" $first $second "$base/native-portrait-lattice-replay-check.json"
~~~
