# MILL 实拍灯强对照中的亮度与色度

本轮补充一组相机设置固定、灯具强度分档的实拍，用于检验参考变亮时是否也会让另一张图染色。沿用原有暖色开关做了素材初检。三档成片可作灯强影响的开发对照，仍缺验证弱定向暖白补光所需的色度与方向记录。[采集论文](https://openaccess.thecvf.com/content/CVPR2026F/html/Pilligua_Evaluating_Low-Light_Image_Enhancement_Across_Multiple_Intensity_Levels_CVPRF_2026_paper.html) · [作者发布](https://github.com/CVC-Color/MILL) · [MIT 数据卡与固定版本](https://huggingface.co/datasets/davidserra9/MILL/tree/761a8e0320fa8e818e5929e0cba269015cd60e06)

## 从原档案取样

MILL 的 Nikon D5200 拍摄使用 ISO 100、f/9 和 1/5 秒。作者记录在无外光房间中调节九盏 Philips Hue 的强度，并用照度计设定档位。先从官方 204,658,447 字节 ZIP 读取 128 KiB 尾部，核对 559 个目录条目。选择按编号最早、9、10 和作亮档参考的 11 都存在的 Test14，避免已知缺失的 Test13 第 9 档。只取这三个成员。三张原发布 PNG 共 1,191,029 字节，包含归档索引的读取范围共 1,316,183 字节。整个发布包留在上游。[事前取样协议](../../experimental/adaptive-reference-20261113/mill-intensity-intake-protocol.md) · [取样校验脚本](../../experimental/adaptive-reference-20261113/fetch_mill_intensity_members.py)

三张是作者发布的 600×400 RGB8 显影 PNG，未嵌入 EXIF、ICC 或伽马标签。本实验按照论文的 sRGB 渲染约定，用原发布像素作显示域比较。固定相机条件来自采集说明，没有独立逐帧曝光、白平衡或灯光色度记录。仅看第 9 档固定了印花浅色抱枕的浅色测区，另登记蓝瓶和黄杯保护区、杯沿和包装角地标。后续没有按读数换区域。第 9→10 档全图零位相关 0.977，两档对比的两个 37×37 地标窗都未检测到整像素平移。第 10→11 档的两个地标窗也未检测到平移。这些检查不能排除亚像素或测区外的局部变化。[固定拍摄登记](../../experimental/adaptive-reference-20261113/mill-intensity-capture.md) · [原文件与四处局部读数](2026-11-29-mill-intensity-workbench-evidence.json)

## 为什么留下灯强对照

旧暖色初检生成了两档关态和开态。关闭原图逐像素保持，布面共同有效覆盖 100%。第 9→10 档的实拍样本中位变化为 (+9,+8,+7) RGB8。对应后期样本变化为 (+1,−1,−4)，两种变化的余弦 −0.457，幅度比 0.305，两档编辑也达不到原素材门槛。反向同样未通过。保留这些开关用于复核，不能作为与真实补光等效的暖色配对。[原有暖色预检](2026-11-24-warm-capture-preflight.md) · [实际四格校验](../../outputs/adaptive-reference-20261113/mill-fixed-intensity-v1/run-a/render/comparison.png)

独立 EGM 复核将可验证的用途限定为灯强压力。亮度与色度分开报告，色度取逐像素 RGB8 差扣除 Rec.709 编码亮度差后的绝对平均值。第 9→10 档布面亮度变化 7.31，扣除亮度后的色度变化 0.93。第 10→11 档分别是 6.12 和 0.91，仅用于趋势检查。蓝瓶变化小，黄杯共同有效像素约 71%–73%，保留描述值。这里测量的是已发布像素，没有逐帧照度值来换算。下次遇到已知只改变灯强的资料，可先按主要用途核查相机、对应位置和色度，再决定是否需要暖色初检。[已登记的工作台补充协议](../../experimental/adaptive-reference-20261113/mill-intensity-workbench-protocol.md)

## 两版软件的实际出片

仍用 MIT Everett 客厅和 Gros 第 2 包冷灯人像作为目标，三张作者发布图分别作为普通参考。稳定 1.3 和 13 号通过正常上传、分析和原尺寸 PNG 导出，强度 80%，手动项默认。离线只比较目标的换档差，没有目标期望风格。表内为第 9→10 档，单位 RGB8。

| 目标测区 | 1.3 亮度变化 | 1.3 色度变化 | 13 号亮度变化 | 13 号色度变化 |
| --- | ---: | ---: | ---: | ---: |
| 客厅左墙 | 1.68 | 0.39 | 2.75 | 0.32 |
| 人像左侧白幕 | 0.14 | 0.20 | 5.74 | 0.57 |
| 人像右颊 | 0.08 | 0.29 | 2.28 | 0.92 |

这组里 13 对参考档位的亮度更敏感，色度在全部评分区仍低于 1 RGB8。客厅灰区、部分人像白幕和人像整图的亮度差超过历史 3 RGB8 诊断线。13 号白幕在第 10→11 档继续变亮，平均增量约 5.30。亮度变化可属于正常参考迁移，这项对照无法单独判定它是否符合用户偏好。它可区分主要表现为变亮与明显染色，不能单凭这些数据解释拉瓦尔场或暖色漏迁移。无需据此改变产品候选或重新启动训练，原暖墙、暖肤及整图风格门槛照常。后续优先取得有相同相机条件、可核对灯色和补光位置的弱定向暖白配对。[客厅成片](../../outputs/adaptive-reference-20261113/mill-intensity-workbench-b/mit-everett_living2.png) · [人像成片](../../outputs/adaptive-reference-20261113/mill-intensity-workbench-b/gros-2.png)

## 复现

本机取件后复核 3 个原文件尺寸、哈希、CRC 与 PNG 头。预检两遍分别 5.945 秒、3.329 秒，11 张 PNG、两份 PP3 与报告逐件一致。工作台原尺寸出片两遍分别 28.334 秒、28.227 秒。每遍 12 张跨图、4 张同图和 2 张图板全部一致。四张同图保持原像素。另从落盘图片独立计算 50 个来源和目标分区读数，核对 1.3 的 6 张跨图走全局路径，13 的 6 张走空间网格。完整媒体、编辑器和权重仅留本机。[证据摘要](2026-11-29-mill-intensity-workbench-evidence.json)

从项目根目录执行取件。下面的出片命令沿用原初检依赖，本机不使用 V 盘时临时映射。若已有固定输入，取件命令只复核缓存。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$sample = "$base/mill-fixed-intensity-v1"
$exp = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$exp;.tools/tf-convert-env/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
& .tools/adaptive-env/Scripts/python.exe "$exp/fetch_mill_intensity_members.py" $sample 9 10 11
if ($LASTEXITCODE -ne 0) { throw 'Capture fetch failed' }
if (!(Test-Path -LiteralPath "$sample/capture.md")) {
    Copy-Item -LiteralPath "$exp/mill-intensity-capture.md" -Destination "$sample/capture.md"
}
if (Test-Path 'V:\') { throw 'V: already in use' }
subst.exe V: (Get-Location).Path
if ($LASTEXITCODE -ne 0) { throw 'Mapping failed' }
try {
    $env:PYTHONPATH = 'V:/;V:/.tools/tf-convert-env/Lib/site-packages'
    $source = "V:/$sample"
    & V:/.tools/adaptive-env/Scripts/python.exe "V:/$exp/warm_capture_preflight.py" `
        "$source/Test14-level-9.png" "$source/Test14-level-10.png" "$source/capture.md" "$source/run-a" `
        --edit 320 5 349 17 --guard 85 77 105 96 --guard 235 173 256 195
    if ($LASTEXITCODE -ne 0) { throw 'Capture preflight failed' }
} finally {
    subst.exe V: /D
}
$env:PYTHONPATH = ".;$exp;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl"
& .tools/adaptive-env/Scripts/python.exe "$exp/probe_mill_intensity_workbench.py" $base "$base/mill-intensity-workbench-new"
~~~
