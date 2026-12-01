# 曝光码值痕迹在多数 JPEG 对照中消失

对已量化的 RGB8 调整整体曝光，有些输出码会合并多个输入码，也可能出现空码。已有图像取证研究利用这类直方图痕迹估计像素映射。本轮将这一思路用于预先固定的 sRGB 曝光模板，只从单张参考的通道直方图判断它是否带有数字改曝光的痕迹。此前的剪白读数需要亮部平台，这里只使用 24–214 的中间码位。 [直方图痕迹的原论文](https://research.coe.drexel.edu/ece/misl/wp-content/uploads/2017/07/Stamm_TIFS_2010.pdf#page=1) · [旧剪白的覆盖范围](2026-12-02-reference-highlight-plateau-exposure.md) · [事前协议](../../experimental/adaptive-reference-20261113/reference-exposure-code-multiplicity-protocol.md)

## 在什么条件下读得到

| 固定开发对照 | 原 RGB8 读数 | JPEG 92／4:4:4 重存 |
| --- | ---: | ---: |
| 16 张人像各施加四档数字曝光，读对次数 | 64／64 | 0／64 |
| 上述 16 张未施加曝光的原片，误报次数 | 0／16 | 0／16 |
| 与相机暗帧亮度匹配的数字压暗，读对次数 | 2／2 | 2／2 |
| 两组手机前后实拍帧，误报次数 | 0／4 | 0／4 |
| 真实作者曝光与 filmic 联合调整，暗版获读 | 0／1 | 0／1 |

已知四档用 −0.24、−0.14、+0.14、+0.24 的自然对数增益。人像原样数字编辑读数的最高模板相关中位数为 0.980，重存后降至 0.174，重存结果最高仅 0.358，低于预设 0.45。人像重存都有足够统计支持，64 次均失败于置信判据。数学阶梯上四档的整数格栅正控均读对，未改图和四档去格栅对照均无读数。JPEG 对数学阶梯保留两档。这些结果表明当前模板识别的是特定量化过程留下的分布痕迹，支持范围受最后的成像与保存过程影响。Mairi 本轮仅作作者暖调负例，两端均未触发曝光。

## 相同亮度的真实与数字暗帧

会议室和办公桌分别取相同手机的 1/48 秒及 1/60 秒曝光对，原尺寸像素的中央共同有效区绿色中位数分别为 123→104 和 120→101。以固定约 −0.36 的数字增益改写较亮帧，暗帧中位数分别得到 104 和 101。两组数字暗帧重存后仍读出 −0.36，最高模板相关为 0.481 和 0.455。相机实拍暗帧均不触发。手机是两个无人场景，数字增益也强于表中的人像档位。该比较尚不能把差异归到原图大小、编辑幅度或场景任一因素。 [取样复现与本机三联图](2026-12-02-phone-exposure-bracket-intake.md)

两次 CPU 运行约 8.20 秒和 8.07 秒，回执逐字节一致。另用标量 sRGB 公式和独立相关运算，从登记直方图复算 198 次读数及判定，并重新从磁盘核对四张原相机 JPEG 的像素哈希和计数。EGM 在运行前复核了数学阴性及匹配门槛。照片和完整计数留在本机。 [逐案数值与哈希](2026-12-02-exposure-code-multiplicity-evidence.json)

停止这套固定码值读法，保留相机对照供其他方法复用。它没有达到普通 JPEG 和真实作者编辑的两道门槛。缺测仍无法确定参考无需曝光调整，因此没有生成或接入新的自动着色候选。普通两图的真实画质、真人评价和完整视频验收继续按原目标推进。

## 复现

沿用旧 Clemons、Gros、作者出片和相机取样目录。测试固定读 `phone-exposure-bracket-source-checked` 与 `phone-exposure-bracket-a`，重建时按取样记录分别对应取件与第一遍预览目录。两遍须指定新的输出路径。

~~~powershell
$env:PYTHONPATH = 'experimental/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113'
$a = "$base/exposure-multiplicity-replay-a"
$b = "$base/exposure-multiplicity-replay-b"
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_exposure_code_multiplicity.py $base $a
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_reference_exposure_code_multiplicity.py $base $b
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/verify_reference_exposure_code_multiplicity.py $base $a $b
~~~
