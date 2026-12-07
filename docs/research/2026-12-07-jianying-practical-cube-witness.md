# 两组剪映人像的测区能用共用的 64 级 CUBE 表达

两张已用于开发的人像共用一张青光参考，另用同一参考加暖。对每张参考，离线拟合一张 64 级三线性色表，再用映色原有的三线性采样器回读。两个镜头的八个脸颊和浅背景测区均低于 3 RGB8，最差为 1.17。这表明固定色表有能力表达这个范围内的颜色关系。下一步仍需验证从普通两图如何自动得到这些颜色关系。 [两张人像的原生对照](2026-12-07-current-course-vs-jianying.md) · [本机局部回读图](../../outputs/adaptive-reference-20261113/jianying-practical-cube-witness-20261207-a/cyan-mp4_off-compare.png)

## 为什么分两步

之前把一个镜头拟合的颜色映射直接套到另一个镜头，浅幕和脸颊误差均超线。先检查两个镜头完全相同的输入颜色是否需要互相冲突的输出。相同 RGB 在普通 CUBE 下只能得到相同颜色。对应的脸颊、浅背景区域没有跨镜头的完全相同 RGB，整幅去边之后的共有颜色像素覆盖约为 10.68%–22.64%。共有颜色中算出的误差下界很低，但覆盖不足，无法据此判断这些人像测区的固定表表现。 [先前跨镜头重放](2026-12-07-jianying-cross-target-luma-rank.md) · [精确 RGB 事前协议](../../experimental/adaptive-reference-20261113/jianying-shared-cube-bound-protocol.md)

实际的 64 级 CUBE 也会在邻近的颜色节点之间插值。第二步固定每通道 64 级，用所有测区的像素拟合，并最小化八区中最差的平均绝对差。每个参考只有一张表，两个镜头共享。分别以未调色预览、同秒未调色实际 MP4 缩放作为输入。输出一律以同一位置的剪映原生预览为目标。已知剪映调色结果参与拟合和评分。 [64 级拟合事前协议](../../experimental/adaptive-reference-20261113/jianying-practical-cube-witness-protocol.md)

## 实际回读

| 两镜头共用的参考 | 未调色 MP4 输入时最差测区 | 未调色预览输入时最差测区 |
| --- | ---: | ---: |
| 青光参考 | 1.169 RGB8 | 0.764 RGB8 |
| 同一参考加暖 | 1.137 RGB8 | 0.656 RGB8 |

最差的 MP4 读数出自第二张人像的右颊。两种输入来源均找到通过 3 RGB8 的色表。 另按原人像口径复算，区域红减蓝最大绝对误差为 1.103 RGB8，参考从青光切到加暖时的红减蓝增量误差最大为 0.888 RGB8。这里的最优表只在八个冻结的测区受到约束。图板中测区以外仍显示原颜色，不能把矩形外的边界当作产品调色表现，也不能凭此判断剪映实际采用哪类渲染。完整画面、不同镜头、动态人物和剪辑软件里的其他插值方式需要各自验证。

这给研发和导出提供一条具体边界。为保住脸颊和浅色区，这些样片目前没有证据要求增加空间自由度。可以先检查为什么自动估计的色调不稳，再决定哪里需要位置相关的调色。构图、局部遮罩或时序造成的空间效果仍通过成片交接；本次的离线色表不进入课程版。 [既有产品和 CUBE 出片范围](2026-12-07-darktable-course-cube.md)

## 复验

两次精确 RGB 审计的 33 张 PNG 和回执一致，四项 CUBE 拟合的 12 张 PNG 和回执也一致。从本机保存的节点重读，再经映色采样器渲染，复核 32 个实际区域误差。合成控制中，两镜头共享同一个已知偏移时误差为零；同一色值向两个目标分别输出且相差 12 RGB8 时，共用表的连续误差下界为 6。首次合成控制发现双精度查表坐标与产品的单精度顺序相差最多约 0.0014 RGB8。将坐标计算顺序与产品一致后，产品回读通过原精度核对。研究分支保存协议、脚本与数值。截图、见证节点和完整图均在本机。 [数值和输出哈希](2026-12-07-jianying-practical-cube-witness-evidence.json)

使用既有研究环境和两份已登记的剪映原生预览、旁路视频。参数依次是归档目录、清单目录与新输出目录。 [Python 环境与输入路径](2026-12-07-jianying-cross-target-luma-rank.md#复验)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_jianying_shared_cube_bound.py" $b 'docs/research' "$b/jianying-shared-cube-bound-$stamp-a"
& $py -X utf8 "$r/probe_jianying_shared_cube_bound.py" $b 'docs/research' "$b/jianying-shared-cube-bound-$stamp-b" --reverse
& $py -X utf8 "$r/probe_jianying_practical_cube_witness.py" $b 'docs/research' "$b/jianying-practical-cube-witness-$stamp"
~~~
