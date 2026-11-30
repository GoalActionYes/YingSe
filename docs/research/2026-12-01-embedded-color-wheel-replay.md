# JPEG 内嵌色轮记录能识别一个后期分量，显示域重放未过线

已核对的暖调雪景 JPEG 内嵌两个活动的 Color Balance RGB 实例，其中一个满足仅使用阴影和中间调色轮、无用户蒙版的固定条件。把这份参数单独交给已有 darktable 4.0.1，在标准色样上切换开关。关闭态与输入仍相差 5.60 RGB8，开启后约 10.4% 的内部色样新增通道端点。两项均未通过预检，停止查表重放，未生成人像候选。[事前协议](../../experimental/adaptive-reference-20261113/embedded-color-wheel-replay-protocol.md) · [读数与原生出图哈希](2026-12-01-embedded-color-wheel-replay-evidence.json)

## 参考文件里能核对什么

只从作者原始 JPEG 的标准 XMP 读取当前有效历史。以模块版本 5 和源混合版本 14 核对启用状态及参数结构。满足条件的第二个实例只设置了阴影色度 0.0793、色相 53.1535°，中间调色度 0.0213、色相 39.36°。另一个活动实例还用到饱和度，未进入此轮单操作试验。技术白平衡版及两个已登记人像 JPEG 未找到符合这一结构的实例。去掉暖调 JPEG 的标准 XMP 时，解码 RGB 逐像素相同，实例资格随记录消失。[雪景原始来源和历史](2026-11-30-playraw-snow-authored-warmth.md) · [模块版本 5 定义](https://github.com/darktable-org/darktable/blob/release-5.4.1/src/iop/colorbalancergb.c#L2245)

再将同一份 XMP 放到技术白平衡版的 JPEG 中。其实际像素保持，解析仍得到完全相同的合格参数。程序能验证字段结构，却无法验证这些字段是否参与了当前像素的生成。此次对作者作品的关联依靠此前的两份原始文件、各自编辑历史和发布说明。普通导入缺少这条外部证据，副本也不应被当成已核验原件。EGM 复核要求把结构识别和来源可信分别记录。[既有通用字段对照](2026-11-20-reference-embedded-edit.md)

## 原生色样给出的实际限制

现有 4.0.1 模块同为参数版本 5。使用在本机验证过的旧版单实例模板，原生场景处理只换入该实例的参数。开关侧车之间只有启用位不同。两遍导出 17×17×17 色样，关闭和开启分别以 8 位 RGB sRGB TIFF 输出，再读同尺寸 PNG。模块文档的输入是场景参照线性 RGB，本次由普通 SDR 交给编辑器。两者行为相同需要实测，版本字段一致不足以保证相同的视觉结果。[4.0.1 参数定义](https://github.com/darktable-org/darktable/blob/release-4.0.1/src/iop/colorbalancergb.c#L2251) · [模块输入和色域处理](https://docs.darktable.org/usermanual/5.6/en/module-reference/processing-modules/color-balance-rgb/)

| 预检 | 门槛 | 两遍实测 |
| --- | ---: | ---: |
| 关闭态相对输入的整图平均绝对误差 | ≤1 RGB8 | 5.6008／5.6008 |
| 内部色样新增通道端点 | ≤2% | 10.388%／10.384% |

端点占比分母为输入各 RGB8 通道均在 16–239 的 216,000 个色样像素，本次没有另按阴影和中间调切分，与协议里描述的分区统计范围有差别。关闭态已经独立超过门槛，所以不改变停止决定。灰色 [128,128,128] 的关闭态仍为同值，开启后为 [143,123,113]，能观察到有方向的阴影与中间调校色。在均匀三维色样上出现的裁切率不代表在人像中的出现比例。完整原作者雪景还包括其它操作，以上是旧版编辑器里孤立的一个分量。[本机关闭色样](../../outputs/adaptive-reference-20261113/embedded-color-wheel-replay-a/chart/off.png) · [本机开启色样](../../outputs/adaptive-reference-20261113/embedded-color-wheel-replay-a/chart/on.png)

两遍用时 13.34、2.77 秒。关闭态逐像素一致，开启态有 209 个像素相差，最大通道差 1 RGB8。两遍预检决定相同。独立从落盘色样重算误差、端点、ICC 和灰轴读数，已有工作台四项测试通过。预检未生成候选查表，后续两张人像和对应 13 号比较均未执行。当前证据支持关闭这套直接移植设计。即使将来单操作重放通过，也还需要核验文件记录与像素的关联，并在普通彩色输入上完成画质验收。

## 复现

使用此前已有雪景 JPEG、4.0.1 运行环境及侧车模板。脚本核对这些字节的 SHA-256。只在本机保存照片、历史、色表中间文件和导出环境。

~~~powershell
if (Test-Path 'V:/') { throw 'V: is already mounted' }
subst.exe V: (Get-Location).Path
try {
    $base = 'V:/outputs/adaptive-reference-20261113'
    $env:PYTHONPATH = "V:/;V:/experimental/adaptive-reference-20261113;V:/.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
    $env:NO_PROXY = '127.0.0.1,localhost'
    $env:OPENBLAS_NUM_THREADS = '2'
    & V:/.tools/adaptive-env/Scripts/python.exe V:/experimental/adaptive-reference-20261113/probe_embedded_color_wheel_replay.py $base "$base/embedded-color-wheel-replay-new"
} finally {
    subst.exe V: /D
}
~~~
