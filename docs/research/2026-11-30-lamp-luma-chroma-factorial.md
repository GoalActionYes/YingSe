# 真实换灯的明暗和色度会共同影响 13 号成片

沿用四组实拍换灯、五个目标及 88 个测区，直接从 13 号工作台导出真实换灯、仅改变参考亮度、仅改变参考色度等对照。83 个测区受到换灯影响，普通参考拆分中没有一个能靠单分量完整复现。直接交换模型输入直方图后，只有 Beyond RGB 参考到第 4 位人物的右颊由色度单独复现。所有实验臂的 88 个测区仍超出相对目标原图的 3 RGB8 保色线。暂无依据把检测或去除参考图的阴影作为首要解法。[事前协议](../../experimental/adaptive-reference-20261113/lamp-luma-chroma-factorial-protocol.md) · [数值和哈希](2026-11-30-lamp-luma-chroma-factorial-evidence.json)

## 为什么拆真实参考

上一轮固定了输出亮度，确认只改色度无法让大部分开发组合保住原色。这次在输入端拆真实换灯，检查 13 号跟随参考的哪种变化，以及压住其中一种变化是否能让输出更接近目标底色。两处现有依赖为 13 号普通工作台的导入、分析和 PNG 导出，以及原有四组实拍和登记测区。20 个参考到目标的方向沿用冻结素材和 80% 强度。两组 FAU 布景共享采集来源，五个目标被各组复用。[固定亮度下限](2026-11-30-reference-exposure-chroma-consensus.md) · [原灯斑与背景拆分](2026-11-29-lamp-spot-surround.md)

把实拍像素减基准，分为三个通道等量变化的 BT.709 码值亮度 Y′，和剩余的色度变化。每像素对两路共用同一个最大合法系数，然后分别朝零取整。纯亮度、纯色度和重新相加的四态精确满足 RGB8 加和。色度臂在原尺寸的附带亮度误差小于 1 RGB8。纯亮度臂在原尺寸保持两路色度。基准、实际换灯、同位置后期暖色及同图仍经普通工作台出片，预测只接收各自的普通两图输入。[四组实拍和后期暖色](2026-11-29-coincident-light-edit.md)

## 成片分区结果

“压力区”指参照实际换灯而变化超过 3 RGB8 的区域。普通拆分中，合成参考首先得使工作台成片在 1 RGB8 内复现实拍结果，并达到方向投影门槛。随后要求单分量复现合成结果的方向和幅度，同时限制另一分量的投影、单臂误差和交互偏差。表内的复现也只表示跟随换灯，与原图保色另外计。

| 实拍参考 | 压力区 | RGB 合成保留实拍响应 | RGB 亮度／色度单臂复现 | 直换入模直方图，亮度／色度复现 |
| --- | ---: | ---: | ---: | ---: |
| MIT 复印室 | 20 | 20 | 0／0 | 0／0 |
| Beyond RGB | 21 | 0 | 0／0 | 0／1 |
| FAU 狮子 | 21 | 20 | 0／0 | 0／0 |
| FAU 杯子 | 21 | 13 | 0／0 | 0／0 |

MIT 去掉参考亮度变化后，11 个已覆盖的测区相对真实换灯成片至少少偏 1 RGB8。一例右白幕由 18.26 降至 16.10，但同场景基准已偏离 12.58。杯子参考到另一位人物时，右白幕由实际换灯下的 86.98 升到只传色度时的 95.43，接近原基准的 96.43。两组例子都远超 3 RGB8 保色线。已登记的后期暖色位于其他物体，仍按跨类保护对照解释。[MIT 到人像的实际成片](../../outputs/adaptive-reference-20261113/lamp-luma-chroma-factorial-a/wall/mit/gros-2/comparison.png) · [杯子到人像的实际成片](../../outputs/adaptive-reference-20261113/lamp-luma-chroma-factorial-a/fau/bmug_w_b-w_r/gros-3/comparison.png)

## EGM 复核与外部工具取舍

EGM 指出 13 号在 RGB8 缩图后会分桶计数，原像素亮度残余小也可能跨越桶边。实测普通图片的仅亮度臂在色度直方图上的总变差最多为 0.0043，仅色度臂在亮度直方图上的总变差最多为 0.0295。Beyond RGB 的合成参考约 19.66% 像素由于色域限制两路缩为零，原合成成片与实际换灯成片相差 1.18–5.18 RGB8，因此该组普通拆分无法单独归因。

补充试验直接交换引擎实际收到的 Y′ 或 Cb、Cr 直方图。两端 40 张正常工作台成片全部逐像素重现。此时 Beyond RGB 的纯色度在一处右颊复现实拍换灯，成片仍偏离目标原图 21.49 RGB8。FAU 两组的纯亮度投影中位数达到 0.85 和 0.79，但单臂误差等条件仍未过线。原有保色失败在两路均保留。模型看到的是颜色计数，指标无法定位具体阴影或分辨照明和后期历史。四组压力对照本轮也不能给出局部风格保留结论。

GitHub 上的 FSD、FSDNet 和 Cast–Attached Shadow Detection 有现成的阴影检测实现。它们适合作为特定的辅助诊断候选。当前线路连单独移除参考亮度变化都没有跨布景保色收益，因此停在公开资料筛查。未下载数据或权重，未安装依赖。下一次候选要在已登记的真正暖墙、暖肤和 Film B 正例中，同时检验目标底色与风格响应。这轮没有产品候选，独立图片、真实评价和视频待开发画质过线。[FSD 发布](https://github.com/IMU-Group/FSD) · [FSDNet 实现](https://github.com/xw-hu/FSDNet) · [Cast–Attached Shadow Detection 实现](https://github.com/cvlab-stonybrook/ShadowDetectionAttached)

## 验证与复现

普通工作台两遍用时 162.59 秒及 152.11 秒。两遍各 184 张 PNG 和 3 份 JSON，共 187 个文件逐字节一致。每遍 20 个同图保持、120 次跨图均走空间路径。80 张旧控制与历史导出逐字节匹配。审计按 140 个目标和参考哈希对复核实际分析路径，重新计算全部测区读数。现有工作台评分与空间渲染各四项自动测试全部通过。

直方图诊断两遍用时 23.50 秒及 23.38 秒，80 张成片与两个 JSON 再次逐文件一致。上述时间均为本机图像诊断，训练时间为零。源码、协议和小型数值证据随研究分支提交，照片、工作台缓存及权重保存在本机。普通 CUBE 只能为同一 RGB 输入提供同一输出，当前空间网格依赖目标位置。

在项目根使用冻结素材和现有研究环境，指定新目录。两个脚本按顺序运行以复现主试验和入模直方图补充试验。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
$code = 'experimental/adaptive-reference-20261113'
$primary = "$base/lamp-luma-chroma-factorial-new"
& ./.tools/adaptive-env/Scripts/python.exe "$code/probe_lamp_luma_chroma_factorial.py" $base $primary
if ($LASTEXITCODE -ne 0) { throw 'Lamp split failed' }
& ./.tools/adaptive-env/Scripts/python.exe "$code/probe_lamp_native_histograms.py" $base $primary "$base/lamp-native-histograms-new"
~~~
