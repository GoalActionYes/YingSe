# 普通 JPEG 上仍能恢复局部对比度，误用曲线会减弱收益

后续复核核对了本轮混合底图。原生渲染读取的是 JPEG，但这里记录的 80% 成片另用了同一目标的 RAW 关闭渲染作为底图。因此本轮 5／6 是该控制条件下的结果。仅用 JPEG 并将开启和关闭渲染统一在同一处理流程后，默认曲线的三个方向中两个完整通过。 [底图复算和实际成片](2026-12-06-contrast-band-profile.md)

把同三张原片分别用默认和较柔和的显示曲线导出，再统一编码为不带编辑历史的原尺寸 JPEG。给定实际曲线和已知局部编辑后，六个方向中五个达到完整门槛，直接调色只有两个。对柔和曲线的三张照片误用默认曲线，完整门槛仍为 3／3，但三个主要测区的误差均增加，人像左颊的风格幅度从 99.1% 降到 78.0%，已靠近原来的 75% 下限。 [事前协议](../../experimental/adaptive-reference-20261113/author-contrast-jpeg-curve-protocol.md) · [六组本机出片](../../outputs/adaptive-reference-20261113/author-contrast-jpeg-curve-20261206-e/compare.png)

## 同一张 JPEG 换处理方式

下表是实际使用较柔和曲线 1.2 导出的三张照片。风格误差衡量从关闭到开启局部对比度时，相对同曲线 RAW 答案的变化。

| 目标测区 | 直接 JPEG | 正确使用 1.2 | 误用默认 1.5 |
| --- | ---: | ---: | ---: |
| 复印室浅色 | 10.266 RGB8 | 0.502 RGB8 | 1.008 RGB8 |
| 客厅应改色区 | 1.013 RGB8 | 0.412 RGB8 | 1.493 RGB8 |
| 人像左颊 | 1.262 RGB8 | 0.394 RGB8 | 1.200 RGB8 |

错用曲线的三个关闭态误差为 0.258、0.473 和 0.347 RGB8，均低于 0.5 的线。底图看起来没怎么变，仍可能掩盖后续风格变弱。三张都过线只能说明本轮 1.2 与 1.5 的组合相容。

默认曲线 1.5 的 JPEG 中，匹配路径通过复印室和人像。客厅的应改色区误差由 2.125 降到 0.480 RGB8，但关闭态整图误差为 0.567，未达到 0.5 的原门槛。直接 JPEG 的关闭态误差也有 0.505。保留此失败，说明在这段压缩与重采样路径下，局部效果改善仍不足以完成整体验收。

## 控制、复验与用途

两条曲线只改 sigmoid 的中灰对比度，从 1.5 调到 1.2。保持原相机显影、三通道输入配置、作者对比度设置、原像素尺度和输出长边 1024。JPEG 从原尺寸 16 位 sRGB 图统一编码成质量 95、4:4:4 的 8 位图，只有 ICC，没有 EXIF 或 XMP 编辑历史。输入准备日志对逐组模块顺序和处理尺寸的检查一致。候选只读取 JPEG 像素和预设曲线，目标 RAW 的开关成片只用于离线对照。 [darktable 对比度控制](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/sigmoid/#module-controls)

工程准入先发现精简历史条目缺少参数尾部三个零字节，渲染器实际输出仍使用默认曲线。该次输出保留且未评分。补齐 56 字节参数并采用导出历史格式后，逐件从正式渲染图核对实际参数。两条逆表确实不同。1.2 曲线有 3,782 个独立有效色块，往返编码误差均值 0.228 RGB8，第 95 百分位 0.793 RGB8。

普通 JPEG 的 sRGB 配置说明编码色彩空间，不能证明之前采用了哪条显示曲线。后续优先用另一类实际显影曲线检验风险，并要求在曲线无依据时能退回现有路径。普通参考自动识别编辑动机、自然度和视频处理仍未形成验收结果。本轮仅保留可复现的开发对照。

正序和反序分别耗时 428.48 和 255.73 秒。两遍 JPEG 解码像素、各 30 份合成成片及对照板逐件一致。另复算 510 项区域读数，4 项工作台回归通过。任一输入的两条曲线保留相同 JPEG 质量表和色彩配置，比较 ICC 内容时只排除创建时间字段。 [复验回执与所有测区](2026-12-06-author-contrast-jpeg-curve-evidence.json)

## 本机复现

沿用[上一轮的环境与固定资料](2026-12-06-author-contrast-tone-inverse.md#本机复现)，复用默认逆表和原始参考编辑。用全新输出目录，第二遍添加 `--reverse`。JPEG、RAW、中间浮点文件、完整成片及编辑配置留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/probe_author_contrast_jpeg_curve.py" $b $cli `
  "$b/author-contrast-equalizer-20261205-c" "$b/author-contrast-precision-20261205-b" `
  "$b/author-contrast-tone-inverse-20261206-b" "$b/darktable-562-module-order-source/iop_order.c" `
  "$b/author-contrast-jpeg-curve-repro"
~~~
