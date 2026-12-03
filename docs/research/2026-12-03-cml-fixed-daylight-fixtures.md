# 固定日光白平衡的真人影棚换灯对照

CML 2024 影棚用同一台 Alexa 35、同一日光白平衡预设和名义 5,600 K 的灯拍摄真人。本轮从现场实测数据选两盏候选灯，先核查人和座位，再用实际成片比较灯光变化与固定后期冷暖。三盏灯的发布帧中没有一组达到逐像素准入。保留供以后核对素材来源与采集条件。 [测光位置和处理流程](https://cinematography.net/2024-LMU-tests/clTestSetup.html) · [实际灰卡校色与普通工作台的前序对照](2026-12-03-cml-gray-card-transfer.md)

## 场记与取样决定

固定此前登记的 Cineo 作为锚。另两盏灯与锚处于同一组同时发布 4,400 K、5,600 K 拍摄的面灯。先按各灯 5,600 K 拍摄的现场仪表记录选择较接近者，要求灰卡处照度相差不过 10%。作者用同一片 Lee 216 扩散，并保留反光板和同档轮廓光。仪表照度是在灰卡处测得，人物脸颊处的照度与灯谱没有单独记录。两版文件均经过曝光校平，不能从导出 JPEG 反算皮肤表面的物理颜色变化。左侧受局部曝光修正的 DSC 色卡不参加测量。

| 灯具 | 现场实测相关色温与照度 | 原始预览判定 |
| --- | --- | --- |
| Cineo Quantum II | 5,130 K，264 lux | 已有锚图 |
| ETC fos/4 | 4,828 K，279 lux | 同时换了人和座位。保留记录，结束该配对，不比较脸部颜色 |
| Creamsource Vortex 8S | 5,582 K，277 lux | 同一布景与座位，姿态仍有变化。只比较分别登记的同部位区域 |

先确认 FOS4 的座位不符合条件，再打开同一候选表里的 Vortex。选择没有参考下游颜色分数。三灯是同一拍摄组，不能当成三种独立来源。 [Cineo 现场记录](https://cinematography.net/2024-LMU-tests/Camera_Lighting_Data/CINEO_5600.csv) · [FOS4 现场记录](https://cinematography.net/2024-LMU-tests/Camera_Lighting_Data/FOS4_5600.csv) · [Vortex 现场记录](https://cinematography.net/2024-LMU-tests/Camera_Lighting_Data/VORTEX_5600.csv)

## 固定冷暖对照结果

Cineo 和 Vortex 的整图零位梯度相关为 0.334，两处脸部地标为 0.015 和 0.030，均未达到 0.60。固定灰板边缘的最佳位置也有两像素移动。按各图中同边的人、同侧脸颊与同一块灰板，固定四处脸颊、灰板和白条。各用 RAWmakase v0.10.0 发布的 Warm、Cool 预设，从同一幅原片导出开关图。原流程准入要求有效覆盖至少 80%、两种变化的平均绝对通道值均不低于 3 RGB8、方向余弦不低于 0.90、编辑／换灯幅度比在 0.75–1.25。两种换灯方向、两种编辑各测六处，24 项均未通过，逐像素准入为零。没有达到进入工作台回归或训练的条件。 [测量原规则](../../experimental/adaptive-reference-20261113/opposed-capture-edit-admission-protocol.md) · [本机实际显影对照](../../outputs/adaptive-reference-20261113/cml-fixed-daylight-fixture-20261203/fixture-grade-comparison.png)

从 Cineo 到 Vortex，中灰板的通道中位数变化是 (+5, +5, +5)，同一幅的 Cool 预设给出 (−8, 0, +5)。幅度比为 1.089，方向余弦却为 −0.184。原 JPEG 和关闭显影的中灰板读数一致。一处左侧脸颊的区级变化为 (+78, +59, +48.5)，远大于固定 Cool 的 (−3, +1, +4)，但姿态和受光有差异，这个例子只说明当前照片的区域统计差异。灰卡近似同照度和相机同白平衡，仍不足以提供局部近似的换灯样本。

## 复现

按证据中的地址、长度与 SHA-256 核对三个发布 JPEG 和仪表数据。两个准入流程输入命名为 `cineo.jpg`、`vortex.jpg`。使用已经核验的 RAWmakase 运行文件及 Warm、Cool 原版 XMP 文件。下面按项目原依赖运行，输出目录应为新目录。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$renderer=Get-ChildItem -LiteralPath "$base/rawmakase-0.10.0-research-runtime/portable" -Recurse -File -Filter rawmakase.exe | Select-Object -First 1 -ExpandProperty FullName
& .tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_cml_fixed_daylight_fixtures.py "$base/cml-fixed-daylight-fixture-20261203" "$base/signature-portrait-opposed-grades-source-a" $renderer "$base/cml-fixed-daylight-fixture-repeat"
~~~

正反顺序显影共六种文件，文件哈希逐件一致，两份报告解析后完全相同。另从落盘图用标准库独立复算了中灰板和两处脸颊的有效像素数、灯色向量与后期向量。 [可运行脚本](../../experimental/adaptive-reference-20261113/probe_cml_fixed_daylight_fixtures.py) · [哈希和完整数值](2026-12-03-cml-fixed-daylight-fixtures-evidence.json)

## 另一组影棚档案的原始材料筛查

CML 的 NFA 2020 是另一次拍摄。作者公开的 Alexa Studio 帧档案为 814,905,441 字节，含同名 ACEScct TIFF 和调色记录 DRX。仅以范围读取 ZIP 中央目录和 30 个 DRX，没有取 TIFF。每个 DRX 核对中央目录、数据长度、文件名与 CRC32，从其中的 `BtThumnail` 读取 576 × 324 的 RGB 预览。最初直接请求取得 18 张，随后经本机代理补齐 12 张。媒体只留本机。 [作者采集说明和素材下载](https://cinematography.net/LED-Camera/LED-Camera-Index.html) · [Alexa Studio 帧下载页](https://cinematography.net/LED-Camera/Alexa-Studio-V-LEDs-2020.html)

依据画面内场记板读取 15 个标称 5,600 K 的拍摄编号。对这 15 张预览的 105 对组合，固定两人眼部的 47 × 47 像素窗口并按原位门槛筛查，没有一对两处均通过，也没有单窗过线。左窗最大零位相关 0.382，右窗 0.205。低分辨率预览只用于决定是否继续花成本取 TIFF，这些分数不代表原尺寸图的配准结果。作者称发布帧已用统一流程做亮度校平，现有记录未单独确认两帧的相机白平衡参数。下一组优先获取固定座位与姿态、带明示白平衡和按档实测的原始录制或 RAW；目前这两个公开档案未补齐适用的真人逐像素照明对照。 [本机完整场记板目录](../../outputs/adaptive-reference-20261113/cml-fixed-daylight-fixture-20261203/nfa-all-slate-labels.png) · [作者实测色温](https://cinematography.net/LED-Camera/measured-ccts.html)
