# 高档混合灯适合压测误染，四处肤色均未接近固定暖调

2026-12-03。对两名已有开发参与者，各比较同一拍摄组内的冷灯直出、冷灯加暖、混合灯直出、混合灯加暖。新生成八张对照图。四处脸颊均未达到原方向和幅度要求，两组也均未通过整图位置检查。从冷灯切到高档混合灯应继续保留为强光压力例，结束追加该灯档的近似肤色取样。[事前协议](../../experimental/adaptive-reference-20261113/gros-mixed-light-look-match-protocol.md) · [本机四态并排图](../../outputs/adaptive-reference-20261113/gros-mixed-light-look-control-a/comparison.png)

## 为什么改用本机原件

第 2 包参与者 5 和第 4 包参与者 16 已在目录中登记，原件服务多次返回 HTTP 502。用于获取文件元数据的公共端点可访问。没有取得四张指定 JPEG，也没有将其他人的照片登记为新增来源。采集方第 4 灯位的冷灯和高档混合灯记录分别为 391 和 745 流明，设置同时改变了光量和光谱。灯光仪表的读数不能直接推导 JPEG 像素变化。因此用同一采集设置下已核验的第 2 包参与者 4 和第 4 包参与者 11 核对这两种变化在照片上的量级。[Gros 等的采集记录，表 2、表 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC6321972/#t0010) · [第 2 包](https://data.mendeley.com/datasets/ycjd7mdsbs/1) · [第 4 包](https://data.mendeley.com/datasets/zsv3bgp7t4/1) · [旧原件登记](2026-11-24-gros-mixed-light-intensity.md)

两组各自的 EXIF 均为 Canon EOS REBEL T2i、ISO 800、f/2.8、1/800 秒、手动曝光和手动白平衡模式。方向和尺寸一致，未嵌入 ICC，沿用 sRGB 解读。白平衡模式无法还原实际通道增益。统一用 384 × 256 工作图和既有左、右白幕及脸颊框。后期使用固定的 OpenStill `golden-hour` 色表及 80% 强度。[色表及读法](2026-11-30-openstill-look-supervision-intake.md)

## 肤色与白幕分别怎样变化

| 原件及测区 | 换灯亮度差 Y′ | 暖调亮度差 Y′ | 暖调／换灯 RGB 变化幅度 | 方向余弦 |
| --- | ---: | ---: | ---: | ---: |
| 4 左脸颊 | +37.66 | +1.62 | 0.158 | 0.610 |
| 4 右脸颊 | +28.26 | +1.83 | 0.276 | 0.720 |
| 11 左脸颊 | +45.90 | +1.20 | 0.092 | 0.591 |
| 11 右脸颊 | +27.68 | +1.97 | 0.270 | 0.779 |
| 11 右白幕 | +4.54 | +2.76 | 0.996 | 0.942 |

Y′ 为共同有效像素的中位亮度差，单位为 8 位码值。四处脸颊的共同有效覆盖为 97.4%–100%，均落在范围要求内，但每处方向都低于 0.90，幅度比都低于 0.75。只有参与者 11 的右白幕在八处中通过区域数值检查。白幕上的换灯变化为 RGB8 `[13, 3, −7]`，暖调为 `[10, 2, −11]`。两组整图的灰度梯度余弦为 0.708 和 0.339，估计最大轴位移为 2.59 和 4.39 像素，均未通过预定整图门槛。对照图中也能看到眼位或头部姿态变化。该右白幕作为局部观察保留，无合格的新增四态组。[完整区域读数及报告身份](2026-12-03-gros-mixed-light-look-match-evidence.json)

旧实测已经显示参考只改混合灯档时，13 号实际导出的白幕最坏变化达 12.33 RGB8。本轮解释了为什么不继续收集高档以构造轻暖肤色材料。以后若新增取样，要在拍摄时控制亮度和位置，并提供可核对的编辑前后图。这批图可继续检验强光引起的误染。新四态为离线生成的参考输入图，13 号未重新出片，也没有运行训练。跨场景画质升级仍待通过原开发门槛。[旧实际导出与回归](2026-11-24-gros-mixed-light-transfer.md)

## 复验

两次本机运行各约 8 秒。八张参考 PNG、一张对照图和一份报告的 SHA-256 逐件一致。独立从 PNG 重算 8 个测区的有效覆盖、方向、幅度、亮度和逐像素差。另用内存 ZIP 核对两组目录选取和拒绝断号。原件、完整报告及生成图保存在本机。每次运行指定新输出目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$script = 'experimental/adaptive-reference-20261113/probe_gros_mixed_light_look_match.py'
& ./.tools/adaptive-env/Scripts/python.exe -W error::RuntimeWarning $script evaluate $base "$base/gros-mixed-light-look-control-new" "$base/openstill-look-intake-source" --archived-controls
~~~
