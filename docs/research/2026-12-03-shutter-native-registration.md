# 浅墙人像的颜色拟合失败有多少来自截图错位

**提取原生截图并校正位移后，两张参考的三次颜色拟合仍超线。** 校正让浅墙照片的误差比等平滑控制低 0.64 和 0.72 RGB8，两个留出折仍有 8.19 和 7.75。白衬衫人像几乎无需平移，仍有 5.93 和 5.99。原定门槛是两折均至多 3。本轮因此没有把任何拟合外推到目标成片。[事前协议](../../experimental/adaptive-reference-20261113/shutter-native-registration-protocol.md) · [本机拟合与作者对照](../../outputs/adaptive-reference-20261113/shutter-lucas-shared-grade-20261203/native-b/comparison.png)

## 控制了哪些因素

从原 PDF 第 160 页的 Im2、Im3 分别提取作者发布的调色前、后截图。两图是 840 × 503 的 JPEG 2000，共用同一个 sRGB IEC61966-2.1 配置。裁切窗口按原空间位置从整页坐标换算，尺寸为 190 × 125 和 144 × 221。衣物和浅墙仍采用原登记位置。文件是出版截图；原 Lightroom 导出与独立拍摄组均未获得。[作者发布图和说明](https://www.behindtheshutter.com/pdf_mag/20-12.pdf#page=160) · [上轮普通入口出片](2026-12-03-shutter-lucas-shared-grade.md)

浅墙、白衬衫的原生梯度余弦分别为 0.950、0.982，校准后的最大轴位移分别为 0.807、0.029 个原生像素。两幅图同向平移半量保留原相对偏移，并引入与对齐臂相当的插值平滑。对齐臂让两幅图向中点移动，和等平滑控制使用同样的有效内区。三次拟合算法不变，在两个交替的 16 像素空间折复算。

| 固定处理方式 | 浅墙两折 MAE | 白衬衫两折 MAE |
| --- | --- | --- |
| 整页原裁片 | 7.63 / 7.62 | 6.48 / 6.60 |
| 直接提取原生裁片 | 9.77 / 9.49 | 5.93 / 5.99 |
| 原生裁片等平滑 | 8.83 / 8.47 | 5.93 / 5.99 |
| 原生裁片向中点对齐 | 8.19 / 7.75 | 5.93 / 5.99 |

首轮同图控制发现，旧相位相关函数在浅墙整页裁片的一个轴上会对完全相同图片报告 0.50 像素。改用同尺寸原生前、后图各自的零位读数核对估计偏差，并从原生前后位移扣除同图偏差。保留原 1 像素上限和 3 RGB8 拟合门槛。最终两个原生裁片的零位读数均接近 0。截图内部压缩和形变仍可能增加误差。对齐可以解释浅墙的一部分偏差，仍解释不了这两个三次拟合失效。[逐折读数、裁片和成片指纹](2026-12-03-shutter-native-registration-evidence.json)

## 全局查表的能力和跨照片限制

只在离线诊断中让精确 RGB8 查表看到两张预期 80% 成片。浅墙、白衬衫分别单图最优的整体 MAE 为 0.96 和 1.84。两张图用一张共同查表时为 0.96 和 1.86，登记的脸部、浅色区也都低于 3。两图共 52,886 个像素，输入颜色完全相同的编码只有 27 种，覆盖浅墙 27 个、白衬衫 28 个像素。共同查表的低误差主要说明，在几乎各自独立的一组输入颜色上，已知答案可以分别写入。由其中一张照片预测另一张时，大多数颜色仍需插值或外推，现有结果未核实这种预测。局部蒙版或增加空间分区暂无证据可以单独修好这两幅图。

两次按相反顺序执行，18 个结果文件逐字节一致。另从落盘图像复算 80% 结果、颜色重叠和整图误差，逐通道在合法范围内检查了 74,652 个公共查表值的上下邻点，未发现能继续降低加权绝对误差的改动。结果供开发定位使用，画质候选和截图之外的正式评估尚未取得。

## 复现

从项目根运行。提取阶段使用桌面绑定的 Python 与 pypdf，分析阶段沿用研究环境。整页输入沿用此前的实际出片目录 `run-b`，照片与全部成片留在本机。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$exp='experimental/adaptive-reference-20261113'
$folder="$base/shutter-lucas-shared-grade-20261203"
$script="$exp/probe_shutter_native_registration.py"
$bundle=(Get-Item (Split-Path (Get-Command pdftoppm).Source -Parent)).Parent.Parent.Parent.Parent.FullName
& (Join-Path $bundle 'python/python.exe') $script extract "$folder/20-12-source.pdf" "$folder/native-sheets-new"
$env:PYTHONPATH=".;$exp;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
& .tools/adaptive-env/Scripts/python.exe $script check "$folder/native-sheets-new" "$folder/run-b" "$folder/native-new"
~~~