# INRetouch 五款共用预设的人像与雪山对照

从作者公开的同一组 Lightroom 预设取得两张不同实拍照片的编辑前图和五款成片。已用稳定 1.3 与 13 号正常导出。预设 4 从雪山借调到人像后，13 号近侧脸颊相对预期误差为 26.31 RGB8，减半仍为 17.21，目标原图自身与预期差 8.46。已知参考前后图的三次颜色映射也未获准用于目标，七个可配准参考的留出误差都超过 3。这批新素材可以复现失败，尚无可晋级的画质候选。[事前协议](../../experimental/adaptive-reference-20261113/inretouch-published-grid-protocol.md) · [本机对照](../../outputs/adaptive-reference-20261113/inretouch-published-grid-run-a/compare.png) · [数值与哈希](2026-12-03-inretouch-published-grid-evidence.json)

## 来源和出片

arXiv v4 图 2 以同列标记共用预设。a0323 为 768×512 的人像，a0178 为 512×768 的雪山。直接取作者放在图 2 的 12 个独立 JPEG，共 2,239,032 字节，逐文件保留发布地址、尺寸和 SHA-256，未截取网页或重采样。JPEG 无嵌入 ICC，本轮在原应用的 RGB8 输入惯例下解码。已保留论文署名、CC BY-NC-SA 4.0 通知与两份 FiveK 研究许可。图件和生成图留在本机非商业课程研究目录。两张底图仍属于 FiveK，拍摄归属和训练重复尚未独立审核。每幅图的五个预设沿用同一底图。[论文和图 2](https://arxiv.org/html/2412.03848v4#S1.F2) · [Adobe 研究许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobe.txt) · [Adobe/MIT 研究许可](https://data.csail.mit.edu/graphics/fivek/legal/LicenseAdobeMIT.txt)

两个工作台各出 12 张正常原尺寸 PNG，共 24 张。每个方向用另一张照片的自然版和五款各跑一次，调色强度 80%，使用默认手动参数。另有四项同图原尺寸检查，全部逐像素保持。工作台只读取目标原图和指定参考图。参考前后图只供离线拟合，目标各款成片在对应出片固定后与目标原图混合至 80% 评分。两个方向分别出片，各方向的目标调整后版本只用于评分。三项人像编辑前后梯度余弦未到 0.90，预设 2、3、5 的人像目标出片保留，逐像素评分缺测。雪山五款及人像第 1、4 款均完成配准准入。浅色区与近中性区按目标原图的颜色阈值提取，不代表白墙标注。

## 看到的好坏案例

| 跨图结果和测区 | 保持原图 | 1.3 | 13 号 | 13 号减半 |
| --- | ---: | ---: | ---: | ---: |
| 预设 1，雪山借调人像 · 近侧脸颊 | 12.23 | 19.92 | 19.03 | 14.75 |
| 预设 4，雪山借调人像 · 近侧脸颊 | 8.46 | 35.86 | 26.31 | 17.21 |
| 预设 4，雪山借调人像 · 浅色区 | 14.77 | 41.88 | 26.01 | 19.06 |
| 预设 1，人像借调雪山 · 全图 | 26.68 | 27.37 | 17.50 | 18.82 |
| 预设 3，人像借调雪山 · 全图 | 30.92 | 46.04 | 34.16 | 29.91 |

单位为相对作者 80% 成片的 RGB8 平均绝对误差。预设 4 的人像，13 号对近侧脸颊的投影为 −1.26，切换到同款调色的参考后，相比使用未编辑参考的输出，脸颊变化仍为反向（−1.07）。预设 1 的雪山上，铺到整图的投影为 0.64，减半后降到 0.32。上述结果同时保留反向迁移与迁移不足，不能靠减弱强度统一处理。

参考前后图通过几何准入的七项均做了同一三次拟合，以棋盘留出块检查。人像参考留出误差为 4.79 和 8.72，雪山五款为 11.03–20.04 RGB8，全部超过 3。三个几何不通过的参考未拟合。离线臂未对目标出片，没有任何一款达到双向条件。这个结果限定在已用的三次全局映射和作者的 JPEG 发布版本，不能由此排除更灵活的全局色表，也不能单独归因给人物分区。若用这组材料定位偏差，最有区别力的后续度量是同一输入 RGB 在同一源图内是否确实要求不同输出以及这种冲突是否集中在受光或局部预设区域，需先消除重采样、全局对比度和压缩的影响。已有研究证明其中一处 S24 混合光例存在全局 RGB 查表限制，不能将该结果移植到这个人像上。[S24 全局表诊断](2026-12-03-s24-secondary-light-rgb-bound.md)

## 复现与核验

将数值记录的 `sources` 数组保存为输入目录的 `sources.json`，按每项 `url`、`file`、`length`、`sha256` 准备图件。与两份研究许可及写有来源署名、论文许可和处理说明的 `figure-attribution.txt` 放在一起。输入图、基础工作台与结果目录分开。以下命令从仓库根目录运行。研究运行时和 13 号权重沿用既有环境。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_inretouch_published_grid.py "$base/inretouch-published-grid-source-a" "$base/inretouch-published-grid-run-new"
~~~

两遍分别用时 79.69、79.17 秒。核对 55 张 PNG、出片回执及结果 JSON，两遍全部字节相同。独立复算 12 个 JPEG、24 张正常导出、4 张同图、目标预期值及 100 项整图／区域误差与投影。本轮没有产品改动。独立自然度评价、候选完整视频处理和发布仍待满足。
