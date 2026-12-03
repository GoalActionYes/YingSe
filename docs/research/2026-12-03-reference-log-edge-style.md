# 局部颜色边缘可读到暖调变化，仍无法跨场景判断编辑开关

将 13 号原图和固定减半作为实际成片对照。新的普通参考读数在 MIT 客厅与 Gros 人像的 16 个输入里判断正确 **8 个**，完整画质通过 **0／4**。MIT 两种编码全部漏调，Gros 两种编码全部误把未编辑档识别为有意加暖。Beyond RGB 的未编辑档保留了原图，有意编辑的四张输入因两组标定意见相反而回退。[事前协议](../../experimental/adaptive-reference-20261113/reference-log-edge-style-protocol.md) · [人像实际成片](../../outputs/adaptive-reference-20261113/reference-log-edge-style-a/gros/png/compare.png) · [室内实际成片](../../outputs/adaptive-reference-20261113/reference-log-edge-style-a/mit/png/compare.png)

## 读数与成片

每张参考独立转到线性 RGB。对相邻亮暗块，比较红绿和蓝绿色比随明暗变化的方向与幅度。固定通道增益在对数块差中会抵消，但实际灯光还有空间分布、材质变化和相机处理。同一风格是否开启由另一拍摄来源的 PNG 中心判定。训练源不读取当前照片的另一灯档，推理给一张普通参考和一张目标原图，配方在此诊断中预先固定为 golden-hour。两种输出路径是保持原图和以 80% 施加已知预设。缺测或标定不一致时复用同输入的 13 号正常出片，实际标准成片在候选回执落盘后读取。[固定图像与基线](2026-11-30-shared-warm-look-shading-bend.md)

24 张参考各方向与尺度均至少 35 个有效块对，超过 32 的最小样本数，全量出片。解析合成的固定通道增益后，特征最大差为 4.66×10⁻¹⁵；让红通道随亮度非线性变化时，描述距离为 1.052。对同一真拍照片，施加预设后的读数都向带编辑的中心移动。按「离未编辑中心的平方距离减去离编辑中心的平方距离」计算，主来源的 8 项同灯变化全部为正，Beyond RGB 用两组中心的 8 项也为正。这个分析来自已知成对开关，用于说明读数确实响应编辑。单张参考的起点随拍摄来源变化，这些得分仍无法给出自动开关。[全部方向、门槛和哈希](2026-12-03-reference-log-edge-style-evidence.json)

实际误调与漏调仍明显。Gros 未编辑参考使双颊偏离其应保持的原图 6.98、6.95 RGB8，左白幕偏离 6.39 RGB8。MIT 的暖调应改变两侧墙，候选整图恢复原片，左、右墙离应有成片分别差 6.97、7.62 RGB8。两组的风格开关响应都是零。13 号原版、固定减半与局部读数三个方案，各自完整过线数均为 0／4。Beyond RGB 两种编码的四张开态因外来源中心给出相反判断回退 13 号，其中 PNG 关灯档左墙开态误差 20.30 RGB8。[Beyond RGB 实际成片](../../outputs/adaptive-reference-20261113/reference-log-edge-style-a/beyond_rgb/png/compare.png)

## 去留决定及复核

停止用这组固定边缘读数、最近中心和既有材料触发暖调。它保留了同一参考的成对方向，但在普通单张参考上没有稳定的绝对起点。继续调整阈值缺少新证据。后续只有新增可跨场景定位这个起点的输入信息，或有同款真实作者成片能给不同场景共同监督，才值得再次进入训练与成片对照。此轮是使用已消费素材的闭集诊断，软件、独立验收、人评和视频均未升级。

初次解析合成图的 8 像素横向亮度差低于协议规定的最小差，未读取照片或生成成片。重建合成图使变化处于既定范围，保留真实输入、特征条件及画质门槛。正式两遍分别耗时 **52.28 与 52.31 秒**，42 张 PNG 同哈希。验证改用逐轴分段求和独立复算有效块数、特征、24 个输出路径，并核对目标预设成片与原归档逐像素一致。完整图与报告留本机。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$root;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py='./.tools/adaptive-env/Scripts/python.exe'
$a="$base/reference-log-edge-style-repro-a"
$b="$base/reference-log-edge-style-repro-b"
& $py "$root/probe_reference_log_edge_style.py" $base $a
& $py "$root/probe_reference_log_edge_style.py" $base $b --reverse
& $py "$root/verify_reference_log_edge_style.py" "$base/shared-warm-look-shading-bend-a" $a $b
~~~
