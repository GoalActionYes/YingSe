# 去掉全图共同校正后，墙面换灯色差扩大

上一轮完整混光校正降低了墙面偏色，也抹掉多数有意暖调。本轮沿用同两处场景、两个实拍灯档和原有温暖风格对照，仅改变模型校正的应用方式。将校正转成线性亮度归一后的对数色度变化，减去全图每通道的中位数，再以原图亮度合成。实际校正不读取墙面测区或作者校准成片。两者只用于离线评分。 [事前协议](../../experimental/adaptive-reference-20261113/miwb-spatial-correction-protocol.md) · [上一轮完整校正](2026-12-06-miwb-single-rgb-pilot.md)

| 场景 931 固定墙面 | 原日光显影 | 完整五份显影 | 五份显影空间残差 | 完整单 RGB 代理 | 单 RGB 空间残差 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 两档换灯的颜色差，RGB8 | 21.07 | 3.66 | 37.09 | 4.50 | 41.27 |
| 把成片放到相同亮度后的换灯差，RGB8 | 21.53 | 1.20 | 38.00 | 2.69 | 41.96 |
| 灯档 13 相对作者校准成片的误差，RGB8 | 18.50 | 3.32 | 39.04 | 3.92 | 47.17 |
| 灯档 13 的有意暖调响应 | 100% | 17.6% | 73.4% | 8.0% | 58.1% |

空间残差保留了更多暖调，但两档颜色差比原图更大。即使把亮度设为相同，差距依然扩大。观察结果支持原工具的全图共同校正对这面墙有实际作用。场景 931 的单 RGB 残差在灯档 12 又将暖调推到预期的 140.7%。场景 954 灯档 13 的单 RGB 残差保留了 99.2% 暖调，墙面相对校准结果误差仍为 28.56 RGB8。灯档 12 墙面的评分有效覆盖仅 0.36%，两档漂移的共同支持为 69.82%，低于 80% 门槛，保留缺失读数。 [数值、文件哈希和两档状态](2026-12-06-miwb-spatial-correction-summary.json)

两条残差路径均未同时达到预设的校准偏差、换灯漂移和暖调要求。结束固定全图中位数扣除。现有成片支持一个开发决策：对这面墙，仅按校正在空间上是否一致，无法区分有意风格和现场灯色。下一条路径须先说明用了什么新线索区分两者，再安排普通双图验证。此次沿用两处开发场景和数字风格对照，未考察真人、独立自然度或视频。 [实时拍摄与独立验收缺口](2026-12-06-adaptive-delivery-gap.md)

## 成片与复验

正序和反序各输出 16 张成片、一张图板及一份完整 JSON，18 项 SHA-256 一致。另从 PNG 独立复算固定墙面 6 项可测校准与暖调评分、931 的换灯差及两处共同覆盖。16 张输出相对各自输入的亮度误差第 95 百分位最大为 0.39754 个码值。均匀数字增益移除和半幅局部校正均通过脚本自检。原有工作台评分测试 4 项通过。

使用上一轮本机环境和固定输入目录。脚本读取两景四档的原日光显影、校准样图及上一轮哈希固定的预测 PNG，无需重新运行上游模型。两遍均使用新目录。图板及完整媒体留在本机。 [环境与来源](2026-12-06-miwb-single-rgb-pilot.md#取样与复验) · [复跑脚本](../../experimental/adaptive-reference-20261113/probe_miwb_spatial_correction.py) · [本机图板](../../outputs/adaptive-reference-20261113/miwb-spatial-correction-20261206-a/compare.png)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$b/rlpixtuner-dependencies-v1/tifffile-2025.5.10-py3-none-any.whl"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$py = '.tools/vision-advisor-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_miwb_spatial_correction.py" $b "$b/miwb-spatial-repro-a"
& $py -X utf8 "$r/probe_miwb_spatial_correction.py" $b "$b/miwb-spatial-repro-b" --reverse
& $py -m unittest -q test_warmth_development_workbench
~~~
