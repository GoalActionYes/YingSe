# 局部颜色接近时，实拍换灯仍留下可测的空间色差

Kingston 灰球和陶盆的真实换灯已通过同区暖调匹配。用这组和既有的 MIT、Gros 两组共同配方，检查参考整幅照片的差异。Kingston 陶盆处实拍换灯与后期暖调的逐像素 MAE 为 **2.40 RGB8**，在整个共同有效像素上为 **8.88 RGB8**。局部方向和幅度接近时，其他位置仍有可用的画面差别。Beyond RGB 保留为压力组。 [事前协议](../../experimental/adaptive-reference-20261113/matched-lamp-chroma-floor-protocol.md) · [Kingston 同区配对](2026-12-05-mit-complete-lamp-screen.md) · [另外三组的同一款暖调](2026-11-30-shared-warm-look-shading-bend.md)

## 色差是否随剔除强边缘而消失

在同一基准参考里，找出原 RGB8 完全相同的像素。任意全局查表都要将这些像素映射成同一颜色。按组分别求实际拍摄与固定暖调的最优中位输出，并在三张图都平滑且无遮挡端点的像素上重算。下表是重现实际换灯时无法消去的误差。

| 参考来源 | 平滑像素占整图 | 三通道全局查表下界，RGB8 MAE | 色差轴下界，R−G 和 B−G 的平均码值 | 上下各一张查表后的色差轴下界 | 相对线性通道比例下界，百分点 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kingston | 20.46% | 3.480 | 1.662 | 1.516 | 0.795 |
| MIT 复印室 | 30.91% | 2.091 | 0.673 | 0.641 | 0.476 |
| Gros 人像与白幕 | 70.86% | 2.272 | 2.814 | 2.598 | 1.017 |
| Beyond RGB 压力组 | 0.02% | 缺测 | 缺测 | 缺测 | 缺测 |

固定暖调的三种平滑区下界都为零。R−G、B−G 能抵消三个编码通道等量加减。补充检查将这些像素的 sRGB 转到线性值，然后计算 R、B 各占三通道总量的比例。固定等比例增益在三种合成颜色上都保持该比例。真实换灯在比例读数上仍存差异。这支持在开发中核对不同位置的相对颜色，也提示位置差异包含多种光照、拍摄或解码因素。三个指标使用不同单位，分别记录。 [数值与哈希](2026-12-05-matched-lamp-chroma-floor-evidence.json)

上下分区在三组平滑材料上只解掉部分差异。按色差轴推得的 RGB8 下界在三组分别约为 0.55、0.22、0.94，不能单独解释超过 3 RGB8 的实际成片偏差。这些下界衡量怎样重现已知参考变化。普通双图没有同场景未调底图，仍需另证如何可靠读取这种空间信息。13 号在分析参考时使用逐通道直方图，参考布局会丢失。保留参考布局是此轮支持核验的条件之一，自动区分现场光和有意风格仍需实际目标成片验证。 [13 号输入边界](2026-11-13-reference-representation-limit.md)

## 复核与复现

两遍约 17.76 和 17.14 秒，12 张见证 PNG 和报告逐字节相同。另从源图重建四套平滑掩膜，逐组重算 160 个重复输入颜色的中位输出。四项工作台已有测试通过。见证图使用已知参考后图求最优查表，属于离线诊断。 [Kingston 本机图板](../../outputs/adaptive-reference-20261113/matched-lamp-chroma-floor-20261205-a/kingston/compare.png)

复用[最近同区匹配对照的本机研究环境](2026-12-05-mit-complete-lamp-screen.md#复现)和固定归档。协议的运行回执包含本机 CRLF 字节哈希，Git 检出时统一 LF。输出指定新目录。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_matched_lamp_chroma_floor.py" $b "$b/matched-lamp-chroma-floor-repro-a"
& $py -X utf8 "$r/probe_matched_lamp_chroma_floor.py" $b "$b/matched-lamp-chroma-floor-repro-b" --reverse
~~~

补充比例读数可从同一支持掩膜复算。以 sRGB 分段传递函数得到线性 R、G、B 后，用两列 R/(R+G+B) 和 B/(R+G+B) 作为输出变量，原始基准 RGB8 的键及同组中位数不变。两列平均绝对误差乘 100，即表中的百分点。
