# 已知 Portra 配方时，先反推显影曲线可重现主要色调

2026-12-04。固定 Redlamp 作者的 Portra 400 第 2 版和三张已配准的公开 JPEG。把默认显影照片先还原到近似场景域，再应用作者查找表，**花卉和山水两张图通过预先固定的成片门槛**。夜景整图也通过，亮近中性色只有 28 像素，按原标准缺测。直接用显示 RGB 给同一张表索引，三个整图均未过线。 [事前协议](../../experimental/adaptive-reference-20261113/redlamp-portra-scene-log-protocol.md) · [数据与哈希](2026-12-04-redlamp-portra-scene-log-evidence.json)

## 为什么两种重放相差这么大

这张表取的是显影曲线之前的场景对数 Rec.2020，表的结果替换原本的显影曲线。JPEG 已经经过默认显影。按作者发布图板时使用的实现，先将 JPEG 换算到线性 Rec.2020，对最低与最高通道反解默认曲线并保持中间通道的相对位置，再把求得的场景值变成查找表坐标。两个方法的表、采样方式、色域变换和 80% 混合均相同，唯一差别是给表的坐标。本轮不拟合曝光、白平衡或局部参数。 [图板发布时的显影代码](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/packages/RedlampKernels/Sources/Shaders/Develop.metal#L405) · [上游表资产](https://github.com/pdcgomes/redlamp/blob/a8ed6f6bfe2a5c35d38dce821cfdc09d7168b42f/packages/RedlampRecipes/Resources/BaseLooks/stock-portra-400%402.json)

| 目标区域 | 直接套表误差 | 先反推再套表误差 | 先反推后风格幅度 |
| --- | ---: | ---: | ---: |
| 花卉整图 | 25.39 | 2.18 | 93.2% |
| 花卉亮近中性色 | 24.27 | 2.63 | 81.1% |
| 山水整图 | 34.50 | 1.92 | 96.3% |
| 山水亮近中性色 | 21.96 | 1.77 | 85.9% |
| 夜景整图 | 8.34 | 1.16 | 90.0% |

误差单位为 RGB8 平均绝对误差。开态评分前已保存成片，关态已知时原图逐像素保持。作者默认显影、色域裁切和 JPEG 量化仍限制可恢复的信息。本轮只重放基本颜色表，作者发布效果中的颗粒、光晕、输出锐化及剩余误差没有分别估计。 [本机成片](../../outputs/adaptive-reference-20261113/redlamp-portra-scene-log-a/compare.png)

## 对下一步的影响

这三张图表明，**在配方和默认显影流程都已知的条件下，普通成片保留的信息足以恢复大部分测到的色调变化**。此前正常 13 号的六个方向均未过线。本轮条件更强，程序事先知道要用哪张表、目标 JPEG 怎么显影，以及何时关掉配方。下一步可固定渲染部分，验证只有目标与参考两张图时，能否选出正确的配方及适配的显影曲线。测试需要无编辑、其他配方以及不同编辑器导出的对照。普通双图跨场景升级、肤色、独立人评和视频仍待验证。 [既有正常双图结果](2026-12-04-redlamp-portra-gallery.md)

## 可复验记录

按源码固定发布资产的 Git blob，并核验展开后的 33³ Float16 查找表身份。两遍耗时 3.19 和 3.17 秒，12 份图和回执逐文件一致。合成检查覆盖 4,096 个 sRGB 往返和 9 个查表坐标。另用解析逆函数、逐点四面体插值和独立色空间矩阵复算 384 个像素，最大通道差为 1 个码值。从落盘图片独立复算 10 个可测区域。原 JPEG、上游表及图件保留本机。

沿用[原工作台研究环境](2026-12-04-redlamp-portra-gallery.md#验证)，从仓库根使用已核验的文件复跑。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$asset = "$base/redlamp-portra-scene-log-source-20261204/stock-portra-400-v2.json"
$gallery = "$base/redlamp-portra-gallery-author-a"
$driver = 'experimental/adaptive-reference-20261113/probe_redlamp_portra_scene_log.py'
$python = '.tools/adaptive-env/Scripts/python.exe'
& $python $driver $asset $gallery "$base/redlamp-portra-scene-log-recheck-a"
& $python $driver $asset $gallery "$base/redlamp-portra-scene-log-recheck-b" --reverse
~~~
