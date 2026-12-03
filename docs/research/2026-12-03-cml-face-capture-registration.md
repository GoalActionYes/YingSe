# 用眼部定位能否恢复同座换灯人像的像素对应

对 CML 公开的同一 Alexa 35、同一日光白平衡、同一位置的 Cineo 和 Vortex 人像做离线配准。用四个眼角估算平移、旋转和缩放，再检查事先登记的鼻孔、嘴角和脸颊。两个真人在肉眼可见的二维位移被修正后，仍未同时通过留出地标与脸颊检查。两种正控都通过。训练所需的真值仍缺可靠的逐像素对应。 [上一轮灯具、相机与位置记录](2026-12-03-cml-fixed-daylight-fixtures.md) · [CML 的测试设置](https://cinematography.net/2024-LMU-tests/clTestSetup.html)

## 只估计二维位移、转角和均匀缩放

同座换灯的照片先前过不了零位筛查。若主要差异是画面平移、头部轻微旋转或大小变化，四个眼角估计的相似变换应当同时恢复鼻孔、嘴角和已有脸颊测区的像素对应。本轮只验证这一个假设，不重调颜色或图像门槛。

手工按坐标图登记眼角、鼻孔和嘴角。鼻孔与嘴角不传入拟合，四个留出点的最大允许误差为 3 个原图像素。随后在上一轮的两个脸颊测区运行原亮度梯度检查。零位相关至少 0.60、最佳整像素偏移为零、相关增益至多 0.02。整组经过这两项联合检查才准入。手工地标有像素级定位误差，梯度测量提供了独立检查。脸颊坐标未改动。 [冻结地标文件](../../experimental/adaptive-reference-20261113/cml-face-capture-landmarks.json) · [既有梯度检查](2026-11-24-warm-capture-preflight.md)

## 实测结果

| 真实换灯照片 | 留出地标最大误差 | 两处脸颊零位相关 | 结果 |
| --- | ---: | --- | --- |
| A | 3.75 px（画面右嘴角） | 0.727、0.233 | 第一处最佳位移仍是 (−2, +1)，第二处相关不足 |
| B | 7.15 px（画面右嘴角） | 0.145、0.121 | 两处相关均不足 |

A 的一处脸颊从 −0.172 提高到 0.727，说明二维修正有作用。该处仍需额外平移，另一处脸颊与嘴角也未通过，因此不能用单个变换把这组的局部测量当成逐像素监督。未输出后期调色评分，现有原片可继续作区域压力对照。 [本机 A 换灯对齐图](../../outputs/adaptive-reference-20261113/cml-face-capture-registration-20261203/run-a/portrait_a-capture-aligned.png) · [本机 B 换灯对齐图](../../outputs/adaptive-reference-20261113/cml-face-capture-registration-20261203/run-a/portrait_b-capture-aligned.png)

两种正控分别用了作者同一帧的灰卡校色图，以及在该图上施加平移、旋转和等比缩放的已知变换。后者的留出点由已知变换生成，只用于检查变换方向和几何测量本身。两个人的四个正控通过。正控校正后四处脸颊的最小相关约为 0.773。两遍共六张输出 PNG 与一份报告逐字节一致，两个真实脸的八个留出距离另用复数形式独立复算确认。 [数值证据](2026-12-03-cml-face-capture-registration-evidence.json)

## 连续原片与复现

CML NFA 2020 目录提供 Vimeo 连续影片入口，但原发布条目本次没有出现可用的匿名下载。作者嵌入播放入口返回 HTTP 401，普通下载路径返回 HTTP 404。2024 评审目录有视频项目，已确认明确下载的发布材料仍为单帧 DPX。另查到 Pixel Cube 的作者页明确还未发布其可控真人采集数据，FlashRelight 的公开样例原人物为生成视频。当前不把播放预览、生成视频或截图计作连续实拍原片。 [NFA 作者资料](https://cinematography.net/LED-Camera/Alexa-Studio-V-LEDs-2020.html) · [LMU 各类公开材料](https://cinematography.net/2024-LMU-tests/) · [Pixel Cube 数据状态](https://yufanzhang82.github.io/PixelCube/) · [FlashRelight 样例配置](https://github.com/vivoCameraResearch/FlashRelight/blob/main/assets/samples.json)

若后续取得视频，按拍摄记录先划分灯档，固定曝光和白平衡，优先用同一次录制中切换灯色前后的连续帧。先只按地标和纹理挑帧，再测颜色，避免通过挑帧让某个调色方案更易过线。现有结果保留作几何拒绝的对照。

复现使用上一阶段的两张换灯 JPEG、此前 CML 灰卡阶段的 5,600 K 校色 JPEG 与原视觉环境。运行后写六张图和一份 JSON。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$research='experimental/adaptive-reference-20261113'
& .tools/adaptive-env/Scripts/python.exe "$research/probe_cml_face_similarity.py" "$base/cml-fixed-daylight-fixture-20261203" "$base/cml-alexa-cineo-portrait-20261203/5600-balanced.jpg" "$research/cml-face-capture-landmarks.json" "$base/cml-face-capture-registration-repeat"
~~~
