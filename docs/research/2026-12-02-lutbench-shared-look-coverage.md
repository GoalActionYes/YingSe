# 同一暖调的多组参考改善了脸部，浅色高光仍偏

LUTBench 的同一款暖调实际作用于不同照片。固定相同拟合器和 8,192 个训练像素，把参考范围从一张照片扩展到四张后，暖调整图误差在三个目标中均下降。街景和山水通过本轮门槛。双人照两处脸部变得更接近作者的调色，但浅色高光偏差增大，因此人像未过线。冷调的四图拟合未达到参考留出块的准入条件，三个目标均无多场景冷调出片。[事前协议](../../experimental/adaptive-reference-20261113/lutbench-shared-look-coverage-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/lutbench-published-look-run-a/compare.png)

## 从确实共用风格的成片得到的结果

本轮选 LUTBench v1 图 1 的三列。S024 的中性中间调偏暖，S036 作冷调对照。五张底图均来自 MIT-Adobe FiveK，输入和两款对应成片分别按固定格位裁取，每格最终 236×117 像素。论文附录另有一张纵向风格画廊，五行没有人物，未计入。公开缩图及配方编号支持对摄影内容不同、已知使用同一调色的比较，原始拍摄身份与完整 RAW 及 16 位成片尚未取得。全部仅作非商业课程开发诊断。[LUTBench 论文与图 1](https://arxiv.org/html/2611.23113v1) · [FiveK 研究许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobe.txt) · [Adobe／MIT 研究许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobeMIT.txt)

每个目标分别和另一张照片做普通两图出片，由 1.3 和 13 号正常应用接口在 80% 强度、默认手动参数下导出。减半臂将 13 号结果与目标原图在编码 RGB 混合。两条离线臂都用已有三次颜色拟合。单参考使用冻结的一对编辑前后，多参考使用其他四张同款照片而不增加总拟合点数。每折先写全部出片和哈希，再用目标编辑版本检查几何和计分。原工作台同图六张逐像素保持。

| 暖调目标 | 原图 | 1.3 | 13 号 | 13 号减半 | 单参考编辑对 | 四组参考编辑对 | 本轮通过 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 双人照片 | 7.16 | 17.42 | 7.28 | 6.59 | 3.15 | 2.51 | 否 |
| 街景 | 8.72 | 41.86 | 14.17 | 8.88 | 3.53 | 2.74 | 是 |
| 山水 | 5.92 | 15.09 | 13.63 | 8.52 | 3.11 | 2.04 | 是 |

单位为相对作者 80% 成片的整图 RGB8 平均绝对误差。发表图已做裁切与缩放，可能影响局部配准、颜色和误差。S024 共用调色比上一轮只按编辑者身份更明确。单参考编辑对仍比产品正常输入额外提供一张参考原图。四组编辑对只用于离线诊断。两版普通两图只用目标原图及单张参考。[上轮真人编辑对照](2026-12-02-commons-authored-portrait-replay.md) · [全部数值与身份摘要](2026-12-02-lutbench-shared-look-coverage-evidence.json)

## 人像的改善和剩余错误

双人照左、右脸部测区的误差，分别从 3.86、3.59 降到 2.20、2.20。编辑响应从约 54%、57% 升到约 80%、80%，超过 75% 下限。与此同时，浅色区误差由 5.12 增到 8.65，响应从 135% 增到 163%，超过 125% 上限。同一个目标改进了肤色，同时更难保持浅色高光。此处浅色区按原图亮度和饱和度取样，含伞面等浅色像素。

双人照全图中，与训练色相距超过 12 RGB 欧氏距离的像素比例由 12.13% 降到 8.73%。新增颜色覆盖区域的误差由 4.51 降到 2.02。另按双人照浅色区复查，两臂都覆盖的 1,539 个像素，误差仍从 3.17 增到 5.14。是否邻近训练颜色不足以解释浅色高光的全部退化，且覆盖度统计未隔离供体内容和三次拟合之间的交互。该结果不支持为同一拟合器继续堆更多参考。冷调的多场景参考误差有 3.07–3.23 的超线项，按原规则停止相应重放，三组单场景冷调和软件基线仍保留。

## 下一步取舍

同款暖色能够在跨内容照片中迁移，增加已知参考的场景范围有一项真实的脸部收益。照片候选需要同时满足肤色与浅色高光。先在能取得未缩放目标成片或完整导出设置的来源上，检验高亮中性色的调色响应，区分拟合误差、参考转换和压缩缩放的影响。多参考拟合的离线结果不用于替换两图算法。现有材料只有一张双人目标原图，仍缺不同拍摄来源的人像、独立照片评价和视频验收。

## 复现与核验

发表图 1 的原始 PNG 为 3,120,288 字节。候选附录图 3,923,157 字节，读取确认其内容后排除。两份原始图及许可文本、本机出片、掩膜和完整回执均保留在本机。两遍用时 24.09、23.81 秒，88 张 PNG 和出片、评分回执字节一致。独立复核 15 项裁取、143 项成片区域、44 项换参考读数、6 张同图以及三个暖调覆盖区的像素计数。EGM 复核后将两臂的拟合点数固定相同，并分开测量共有覆盖与新增覆盖。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_lutbench_shared_look_coverage.py'
& $python $script "$base/lutbench-published-portrait-source-a/teaser.png" "$base/lutbench-published-look-new"
~~~

源图相邻放置 `LicenseAdobe.txt`、`LicenseAdobeMIT.txt`、`figure-attribution.txt`。前两项取自本文所引官方许可。署名写入来源、论文作者、论文许可和裁切／生成说明。
