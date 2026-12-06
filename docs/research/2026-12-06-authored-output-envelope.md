# 挑选和混合已有成片，仍无法重现这四组真实调色

把同一批 Gold 200 与 REPID 真实作者对照上的旧结果放进同一个测试。八套普通双图输出和原图回退使用相同目标、参考状态及 80% 基准设置。其中 13 号减半是刻意加入的对照。四个方向都找不到一家能同时过未编辑、已编辑和编辑增量三项门槛。由离线答案为每个像素选出误差最小的旧输出，完整通过仍为 0／4。该逐像素对照比较两态的总误差，不能单独证明所有其他选择都不可能。 [事前协议](../../experimental/adaptive-reference-20261113/authored-output-envelope-protocol.md) · [本机原成片与离线选择](../../outputs/adaptive-reference-20261113/authored-output-envelope-20261206-a/compare.png)

为检验权重还有多少改善空间，把每个像素能用到的颜色范围算出来。先允许红、绿、蓝各任选值，随后检查三通道共用任意混合权重，把 RGB8 取整带来的最好情况也算进去。下表是严格的误差下界。高于 3 RGB8 的区域，仅靠这些输出的混合无法达标。

| 实拍目标 | 判定范围 | 三通道共用权重的最低误差 |
| --- | --- | ---: |
| Gold 200 室内人像 | 前后共用权重时的左颊编辑增量 | 4.23 RGB8 |
| Gold 200 室外人像 | 有意编辑时的右颊成片 | 10.76 RGB8 |
| REPID 0804 | 有意编辑时的人物外区域 | 5.46 RGB8 |
| REPID 1831 | 有意编辑时的脸部 | 6.65 RGB8 |

D-LUT 只在室内 Gold 200 和 REPID 0804 有同输入、同尺寸的实际成片。加入后两组下界分别为 3.83 和 5.40 RGB8，仍超过既定门槛。室内人像的排除依赖前后两态共用权重，不能据此排除随参考状态变化的权重。其余三个方向的成片下界不依赖这一假设。 [本机误差位置图](../../outputs/adaptive-reference-20261113/authored-convex-support-20261206-c/compare.png)

有真实参考前后图的对照仍为 4／4。当前证据支持的下一项研发问题，是普通参考缺少足以生成正确颜色变化的信息，特别是室外右颊以及 REPID 的人物和环境。结束在这八套固定输出上训练版本选择或固定区域混合。复印室等已知编辑的 JPEG 渲染修复继续作为单独的可复现对照。上述四组均为旧开发素材，不能推为总体效果或正式自然评价。 [完整前后参考控制](2026-12-06-authored-reference-original-axes.md) · [已知操作的 JPEG 底图](2026-12-06-contrast-band-profile.md)

## 复验

旧输出选择两遍分别用时 61.89 和 29.55 秒。纳入取整余量后，共用权重的两遍用时 13.84 和 12.98 秒。两项合计 26 张 PNG 在反序中逐张一致，两份数值结果一致。独立复算六个关键区域的下界，另用 2,000 个随机混合的单态和增量样本核对取整边界，4 项已有工作台评分测试通过。初算共用权重时忽略了取整可能减少误差，最终结果均使用补齐余量后的计算。开发照片、完整成片和本机环境留在本机。 [数值摘要和哈希](2026-12-06-authored-output-envelope-evidence.json)

沿用[现有研究环境](2026-12-06-paired-hue-saturation.md#复现)。两条命令均可换新输出目录加 `--reverse` 复跑。

~~~powershell
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_authored_output_envelope.py" $base "$base/authored-output-envelope-repeat"
& .tools/adaptive-env/Scripts/python.exe -X utf8 "$research/probe_authored_convex_support.py" $base "$base/authored-convex-support-repeat"
~~~
