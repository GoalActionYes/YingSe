# 增益图能补出高光层次，普通参考调色还需要编辑证据

## 相同主图和增益像素也可显示不同的亮度

libavif 发布的三份文件来自同一张 iPhone 照片，逐像素核对确认主图和辅助灰度图完全相同。把旧版 MakerNote 参数替换成已发布的第二版 XMP 字段后，按 Apple 曲线计算的 HDR 亮度在 SDR 最亮 5% 像素中，比例的中位数变为原来的 **78.1%**。第 5／95 百分位为 65.6%／87.6%。第三份文件含两种参数写法，本轮只核对像素一致，不判定渲染优先级。仅凭增益图及最大亮度参数无法确定 SDR 调色应采用多强的曝光变化。 [固定样例和来源](https://aomedia.googlesource.com/libavif/%2Bshow/90d3b6661e1475bb1652cba7d85c24f8c748ab07/tests/data/README.md) · [Apple 曲线](https://developer.apple.com/documentation/appkit/applying-apple-hdr-effect-to-your-photos) · [事前协议](../../experimental/adaptive-reference-20261113/reference-hdr-aux-protocol.md)

Eric Chan 的一例窗户样片，主图有 **3,921** 个三通道均达到 254 的像素。按随文件发布的兼容参数复算，近白区域的线性亮度第 5／95 百分位从约 0.992／1.000 变为 4.738／6.820，以参考白为 1。比值 1.44，达到了事前的信息量要求。另一例鸟照没有符合近白门槛的像素，无法按这一规则判断。窗户图的不同作者演示版本也表明，保留 SDR 主图或优先保持 HDR 显示可以导出不同结果。有些对照 SDR 主图的平均误差低于 0.001 RGB8，HDR 最亮区域仍有明显亮度差异。 [作者展示](https://people.csail.mit.edu/ericchan/hdr/mono-gain-map.html) · [公式与 HDR 亮度单位](https://helpx.adobe.com/camera-raw/desktop/hdr-and-advanced-output/gain-map.html)

MakeHDR 室内合成对照验证了另一种情形。可仅以普通 JPEG 为输入生成增益图。发布文件的主图三个通道平均有符号变化均小于 0.06，但平均绝对像素差为 1.01 RGB8，不能称逐像素不变。其近白区域的重建亮度分位比为 1.02，本轮未达到 1.10。作为格式测试单独保留。 [发布方说明](https://makehdr.com/press/README.txt)

## 13 号实际出片

三种 iPhone 参考文件、只保留主图和原 Display P3 ICC 的 PNG，给同一室内目标以 80% 强度出片，**四个原尺寸 PNG 逐字节相同**。首次探针误将色彩配置与辅助图一起移除，结果平均差 0.675 RGB8。用工作台解码记录定位到配置差异后，将无配置输入另存为负控。保留配置时四种参考的模型输入像素也完全一致。同图导出逐字节复现目标原文件。现有结果支持保留 SDR 主图的颜色管理，暂不把附带的 HDR 数据用于自动加强或压暗参考风格。 [源文件、ICC、成片哈希与数值](2026-12-03-reference-hdr-aux-evidence.json)

## 复现

使用 15 张已校验的开发和技术素材。全量 25,481,567 字节，超过事前记录的 24 MB。复算使用 Pillow 13.0.0 和 NumPy 2.5.4。源文件、辅助数据、完整成片和两份工作台回执留本机。正序、反序报告 SHA-256 均为 `fa7c72b0648ad27e274e8dcae8940706a8dca8035fa294ed46b9bf6d0dce5f7d`。单独复算 iPhone 最亮区的比值和窗户的 3,921 个高光像素，核对两套各六张实际导出的身份。两份样例的 MPF 主图长度与实际辅助起点有偏差，探针以固定源哈希、索引的辅助起点与实际 JPEG 起止标记交叉确认，不据此放宽产品读取规则。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$stage="$base/reference-hdr-aux-20261203"
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$target="$base/pixls-creator-gold200-prepared-a/a/home-off.png"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_hdr_aux.py "$stage/source" $target "$stage/recheck"
~~~
