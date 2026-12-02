# 用原片核实已知配方后，保住 Gros 暖调并避免 JPEG 误染

2026-12-03。对同一批实际出片执行一个新检查。先找回参考原片，再用已有公开色表逐一重建参考。只有重建与输入全帧相等时才重放相应颜色表。六个开发正例全部过原有图像门槛，较上一轮增加了 Gros 的两种编码。仅重新编码的两张原图也逐像素保留目标。保留已知配方的重放证据，继续核验实际用户素材能否覆盖这一输入条件。[事前协议](../../experimental/adaptive-reference-20261113/certified-library-look-protocol.md)

## 实际成片

| 输入 | 上轮三次拟合的整图误差 | 本轮整图误差 | 上轮 → 本轮整图风格响应 |
| --- | ---: | ---: | ---: |
| MIT 暖调 PNG | 0.48 | 0.00 | 98.2% → 100% |
| MIT 暖调 JPEG85 | 0.53 | 0.00 | 100.1% → 100% |
| Gros 暖调 PNG | 2.11 | 0.00 | 71.0% → 100% |
| Gros 暖调 JPEG85 | 2.17 | 0.00 | 69.5% → 100% |
| REPID 1831 → 0804 | 0.77 | 0.77 | 97.7% → 97.7% |
| REPID 0804 → 1831 | 0.58 | 0.58 | 100.6% → 100.6% |

单位为 RGB8 MAE。前四个正例使用同一张已登记的 `golden-hour` 表合成参考。这张表也在固定库中，所以与该操作的目标预期逐像素一致。这里验证的是从多个可能操作中核实并重放已登记的操作。REPID 是两组真实发布的正 25 编辑，未匹配库内表，输出沿用上轮已取得的可重复成片。Gros 两张暖调成片的脸及浅色区也通过原门槛。 [Gros 本机成片](../../outputs/adaptive-reference-20261113/certified-library-look-a/gros-jpeg/compare-base-on.png) · [上轮实图与档位勘误](2026-12-03-reference-original-library.md)

四张基准灯未编辑参考都保留目标。Gros 仅重新编码的 JPEG 上轮引起 1.85 RGB8 的整图偏差与 −4 RGB8 的红减蓝中位变化，现为零。四张真实换灯和四张同时换灯再加暖的输入，无法用受检配方完整重建，全部保留上轮回退结果。只换灯时原成片仍有明显偏差，同时换灯再加暖时预期暖调仍无法准确重放。两张 REPID 未编辑参考、同图旁路、原片缺失和原片歧义也逐像素核对。 [本机仅重新编码对照](../../outputs/adaptive-reference-20261113/certified-library-look-a/gros-jpeg/compare-base-off.png)

## 为什么这一轮有改善

上轮即便找对参考原片，仍要从照片已有颜色拟合完整变换。在本轮，四个已知正例的配方通过全帧验证后，直接用完整查表重放。这样能覆盖目标图里参考未充分展现的颜色。JPEG 读取输入自带的量化表和色度采样，用原尺寸重新编码。若参考是未经编辑的原片压缩副本，恒等假设优先，通过时目标保留原色。这是可观测的输出条件。照片里的颜色有限，尤其经过 JPEG，无法用一次全帧等值证明作者用过哪张表。JPEG 观察只覆盖原样加上排序后的五张表。

已知配方组的参考成片先沿用生成文件时的 80% 调色；目标再按映色的 80% 强度复现参考修改。在线性叠加的 RGB8 输出差上，两步的名义有效力度约为固定配方满量的 64%，并有两次量化。比较各臂沿用同一目标定义。REPID 原有真实正 25 成片只在目标侧按 80% 混合。分区域的预期与评分文件由上一轮固定归档提供，匹配调用不读取目标真实效果或测区。

## 当前适用边界

五张原片是预登记的已用开发素材，固定库来自已有 CC0 色表数据。对陌生参考，需要先通过原片匹配，随后还需要足够的配方和相容的编码。嵌入 ICC、旋转的 JPEG 以及不能精确重建的输入保留原路径。Gros 与 MIT 共用一个已入库配方，这组受控通过不能给出真实原片命中率或开放配方覆盖率。EGM 复核后追加了去掉正确配方的对照。去掉生成表及完全相同的表后，四个正例均找不到可核实的替代表。PNG 核查覆盖库内满足抽样等值的全部表，JPEG 涵盖恒等和五个候选。要成为软件升级还需新来源、真实作者色彩、功能回归、独立人评和视频验证。课程演示继续用原稳定版。

## 复现

沿用上轮已冻结的输入、13 号 HTTP 归档及实际区域。源照片、完整输出及运行环境留本机。

两遍分别用时 72.97 和 74.89 秒，第二遍反序枚举目录与色表，36 份文件逐件同哈希。独立复算 92 个区域评分，并验证 90,302 个抽样像素的查表、量化与强度顺序。八份原归档 JPEG 全部用质量 85、4:2:0 按字节复现。结果 SHA-256 为 `075f206b4362f7a2036e83ddbeef8a9bcd1b1381ab632f488480e9b7678112e0`。固定库身份、补对照和编解码版本见数值摘要。 [公开数值摘要](2026-12-03-certified-library-look-evidence.json)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$python = './.tools/adaptive-env/Scripts/python.exe'
$root = 'experimental/adaptive-reference-20261113'
$a = "$base/certified-library-look-check-a"
$b = "$base/certified-library-look-check-b"
& $python "$root/probe_certified_library_look.py" $base $a
& $python "$root/probe_certified_library_look.py" $base $b --reverse
& $python "$root/verify_certified_library_look.py" $base $a $b "$base/certified-library-look-check.json"
~~~
