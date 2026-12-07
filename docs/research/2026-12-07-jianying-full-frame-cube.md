# 共享 CUBE 的全画面验证受旁路输入影响

在两个已归档的剪映人像镜头中，把未调色预览作为输入时，针对同一加暖参考拟合的一张 64 级 CUBE，通过了两张完整画面的留出检查，平均误差为 1.18／1.26 RGB8。把真实导出的未调色 MP4 取帧作为输入后，即使为每个镜头分别拟合，仍有局部区域超线。用实际视频交接时，先要控制旁路预览与实际解码帧的差异。 [本机预览输入成片](../../outputs/adaptive-reference-20261113/jianying-full-frame-cube-20261207-a/warm-preview_off-comparison.png) · [实际 MP4 输入成片](../../outputs/adaptive-reference-20261113/jianying-full-frame-cube-20261207-a/warm-mp4_off-comparison.png)

## 这次覆盖了什么

此前的 64 级 CUBE 只对八个脸颊和浅背景矩形求解。这次事先把两个完整画面按 32 像素棋盘分开。每个镜头用约一万个训练像素拟合，另有 92,314 个留出像素用于核验。共享表和按镜头拟合用同样的格点、采样、正则、强度和评分。留出画面外仍保留四个原始脸颊和浅背景测区供对照。结果基准是两个剪映 11.9.3 的 80 档原生预览。 [事前协议](../../experimental/adaptive-reference-20261113/jianying-full-frame-cube-protocol.md) · [此前八区证据](2026-12-07-jianying-practical-cube-witness.md)

| 参考与输入 | 共享表留出均值，人像一／二 | 共享表最差留出块，人像一／二 | 原门槛 |
| --- | ---: | ---: | --- |
| 加暖，旁路预览 | 1.18／1.26 | 3.40／3.14 | 两张均通过 |
| 青光，旁路预览 | 1.26／1.31 | 3.58／3.21 | 仅第一张通过。第二张右颊红蓝误差 3.95 |
| 加暖，实际旁路 MP4 | 2.11／1.81 | 9.06／6.96 | 两张均未过 |
| 青光，实际旁路 MP4 | 2.19／1.87 | 9.10／6.83 | 两张均未过 |

表内单位为 RGB8。逐镜头拟合后，实际 MP4 路径最差块仍有 6.88–9.15 RGB8。共享表的明显失败块训练颜色覆盖为 78%–100%，不足以用普遍缺色解释。另从两种未调色输入直接复算：实际 MP4 与旁路预览的留出平均差为 2.31／1.81，实际 MP4 路径的块错误与这份旁路差在四组的相关系数为 0.92–0.95。第一张人像的最差块在未调色输入间已经相差 7.58。这说明需优先核对旁路对齐和颜色输入域，再解释局部差别；本轮没有判定偏差来自何种压缩、采样或视口变换。 [逐项错误与复验](2026-12-07-jianying-full-frame-cube-evidence.json)

## 对导出和算法选择的影响

四份离线共享 CUBE 已实际用 FFmpeg 三线性重放，和映色 Python 采样器的八份整图输出最多相差 1 RGB8。这验证了色表读写和取样；与剪映效果的差主要需要从前面的输入和拟合检查解释。加暖预览有完整画面见证，青光仍有局部未过线。拟合过程中用到了剪映目标预览，因此这些色表只能作为离线对照。普通参考和目标自动估计、运动与遮挡、Premiere 或达芬奇的导入仍待各自验证。 [此前软件实际 CUBE 交接](2026-12-07-shotcut-course-handoff.md)

## 复现

两次交换执行顺序分别用时 9.27 秒和 9.44 秒。36 张输出 PNG、4 份 CUBE 和完整回执逐字节一致。另读取原始预览及结果复算留出块、八组整图的测区和外部回读误差，核对 CUBE 为完整 64 级节点。两次试验都通过恒等、共同偏移与互相冲突的合成控制。素材、整图和 CUBE 留本机。

使用[既有 Python 环境与归档](2026-12-07-jianying-heldout-mapping.md#本机复验)。外部回读复用现有带 `zscale` 的 FFmpeg，显式控制浮点输入输出。按以下命令向新目录运行。 [外部回读链](2026-12-07-course-cube-output-quantization.md)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 "$r/probe_jianying_full_frame_cube.py" $b 'docs/research' "$b/jianying-full-frame-cube-$stamp-a"
& $py -X utf8 "$r/probe_jianying_full_frame_cube.py" $b 'docs/research' "$b/jianying-full-frame-cube-$stamp-b" --reverse
~~~
