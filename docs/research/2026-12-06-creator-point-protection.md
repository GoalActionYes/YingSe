# 单点保色在白球服局部成立，固定选区覆盖不足

在同一份分区成片上只加一个由创作者指定的保色点。白球服点附近与原片的色度差从 **10.86 降到 1.38 RGB8**，背景冷调响应仍为 **86.2%**。四组中只有这一组同时达到预先规定的点附近保色和背景门槛，低于至少两组的要求。 [事前协议](../../experimental/adaptive-reference-20261113/creator-point-protection-protocol.md) · [本机前后对照](../../outputs/adaptive-reference-20261113/creator-point-protection-20261206-c/creator-point-comparison.png)

| 点选位置 | 有保护权重的像素数 | 点附近原色误差，分区 → 点选 | 背景风格响应，前后 |
| --- | ---: | ---: | ---: |
| 滑雪人物红夹克 | 2 | 3.55 → 3.53 | 87.9%／87.9% |
| 观众前景红光头发 | 2,220 | 4.58 → 0.01 | 33.9%／33.9% |
| 白球服 | 613 | 10.86 → 1.38 | 86.2%／86.2% |
| 机房人物面部 | 287 | 0.40 → 0.31 | 74.5%／74.5% |

点位只看目标原图选定。这些点模拟创作者表达意图，原目标、带风格参考和分区成片用于生成结果。保护范围从目标原图中的点和颜色连通性计算，测量背景和人物用的标注只在落盘后参与评分。保护区域之外逐像素不变，最大亮度差不超过 0.5 RGB8。核对六个无点全图状态、八个真实作者开关状态和四个无人局部／基础状态，结果与各自的原分区成片逐像素一致。 [原分区的整体画质结果](2026-12-06-region-neutral-offset.md)

四个例子中，滑雪服的高对比细节使固定连通区域只剩两个像素。观众头发的局部误染减少，但参考风格在该例背景上本来就没传到位。白球服达到点附近的保色门槛，整个人物和人物中性色仍未达到原门槛。不能以一个局部正例替代跨场景画质交付。

## 全图改动量与复验

在浮点空间匹配改动量的全图回补，量化到 RGB8 后改动消失。补做落盘对照时，白球服局部全图平均改动为 0.0566 RGB8，均匀回补首次达到这一量级时跳到 0.1300 RGB8。均匀回补改变了更多像素值，白球服点附近与原片的色度差仍为 10.86。单一均匀强度无法在该组精确匹配量化后的改动预算，因此结果只支持此组以较少的实际改动把更集中区域保回来。没有改变局部候选、点位或晋级门槛。 [区域量化、失效原因及哈希](2026-12-06-creator-point-protection-evidence.json)

两遍交换顺序共 63 个产物逐字节一致，预测索引的序列化键序不同，数据内容一致。补全对照前后，52 张局部和浮点对照出片均逐字节一致。另从落盘图复算四组点附近色度、背景投影、原亮度误差和保护区外不变。既有工作台评分测试 4 项通过。局部结果依赖一处明确的创作者输入，且本轮未达到预先要求，未接入产品。若后续继续研究创作者意图，可检验覆盖多色织物的一笔区域是否比单点可靠。跨场景自动画质和独立验证仍按原标准。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
& '.tools/vision-advisor-env/Scripts/python.exe' -X utf8 "$research/probe_creator_point_protection.py" $base "$base/creator-point-repro"
~~~
