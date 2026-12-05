# 去掉匹配输入的颜色后，跨场景对应仍不足以调色

比较彩色和灰度两种局部特征匹配，两者最终都从原彩色参考取色。12 组普通目标与参考中，灰度在 9 组提高了平均匹配置信度。两种方法的最高置信度分别只有 0.0111 和 0.0204，均低于既有空间渲染器的 0.10 门槛。24 张诊断成片全部逐像素回退到目标原图。 [事前协议](../../experimental/adaptive-reference-20261113/achromatic-diffusion-matching-protocol.md) · [证据与文件身份](2026-12-06-achromatic-diffusion-matching-evidence.json)

此前的特征匹配曾因灯光不同而选错材质。本轮用已有 SD1.5 中间特征，在相同的第 261 扩散步、上采样块索引 1（从 0 起算）及配对噪声下比较彩色和灰度。空文本、384 分辨率、两份噪声平均是适配本机的固定设置。采用 DIFT 的特征取法，不用模型合成新的人脸或背景。两臂用同一局部 RGB 渲染器与 80% 强度，评分使用已有正常入口出片及原有区域、作者参考与误差门槛。作者成片与区域在预测回执保存后才读取。 [DIFT 作者实现与特征设置](https://github.com/Tsingularity/dift) · [早先的容量与匹配问题](2026-11-29-partial-semantic-color.md)

| 开发用例 | 脸部误差，13 号 → 灰度匹配 | 浅色误差，13 号 → 灰度匹配 |
| --- | ---: | ---: |
| 湖边人像 | 61.27 → 57.61 | 15.34 → 22.42 |
| 森林人像 | 5.26 → 11.49 | 18.60 → 14.81 |
| 蓝色海岸 | 26.97 → 58.46 | 19.35 → 56.92 |
| REPID 1831 有意暖调参考 | 8.54 → 17.24 | 7.40 → 15.74 |

误差单位为 RGB8，均以该案例实际指定的目标成片为对照。湖边人像原脸色响应为 −6.6%，灰度臂回退后为零，仍缺少正确方向。森林人像浅色误差下降的同时，脸部更远离预期且各处风格响应归零。在两个未编辑 REPID 方向，保持原图运作符合该组要求，因此两臂各完整通过 2／11。所有应迁移风格的方向均未通过，九个方向中至少一个关键区比 13 号退化超过 1 RGB8。花树人像维持展示图对齐缺测。 [画廊本机对照](../../outputs/adaptive-reference-20261113/achromatic-diffusion-20261206-a/gallery-compare.png) · [作者暖调本机对照](../../outputs/adaptive-reference-20261113/achromatic-diffusion-20261206-a/repid-compare.png)

直接抽取同一画面彩色版和灰色版的特征时，灰度臂逐值一致，匹配置信度为 1.000000。彩色臂的两份特征不同。此控制绕过同图快捷返回，确认两臂确实分别使用了指定输入。真实跨场景失败发生在有效对应不足。结束这一固定灰度条件及匹配方式，不以放宽门槛或取消回退解释为改善。后续需有独立证据直接给出目标的预期颜色变化及作用范围。候选、独立评价、真人自然度和视频验收仍待完成。

## 复现

正反序 56.70 和 51.80 秒。60 张成片与原图、2 张图板、2 份 JSON 共 64 件逐字节一致。核对三个主要模型权重与原资产清单的哈希及文件长度，逐件核对 24 张诊断输出与输出回执一致，并等于对应解码原图。4 项工作台回归通过。无需下载新资产。模型、参考照片与完整生成目录保留本机。 [使用的基础权重版本](https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5/tree/451f4fe16113bff5a5d2269ed5ad43b0592e9a14)

~~~powershell
$root = (Get-Location).Path
$b = "$root/outputs/adaptive-reference-20261113"
$r = "$root/experimental/adaptive-reference-20261113"
$vendor = "$root/.tools/StyleGallery-audit/vendor"
$model = "$root/.tools/StyleGallery-audit/source/pretrained_models/runwayml_stable-diffusion-v1-5"
$py = "$root/.tools/vision-advisor-env/Scripts/python.exe"
$env:PYTHONPATH = "$root;$r;$vendor;$root/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;$root/experimental/skin-protection-20261019/runtime/Lib/site-packages;$b/rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
& $py -X utf8 "$r/probe_achromatic_diffusion_matching.py" $b $model "$b/achromatic-diffusion-recheck-a"
& $py -X utf8 "$r/probe_achromatic_diffusion_matching.py" $b $model "$b/achromatic-diffusion-recheck-b" --reverse
~~~
