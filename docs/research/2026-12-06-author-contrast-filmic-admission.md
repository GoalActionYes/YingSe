# 关闭态往返稳定，仍会放行错误的局部对比度调整

在同三张 RAW 上使用 darktable 内置 Filmic RGB，导出没有编辑历史的普通 JPEG。随后按默认 Sigmoid 反演并重放已知局部操作。三张 JPEG 的关闭态往返误差都低于 0.5 RGB8，按这条检查都会放行。开启调色后，客厅近中性色新增超线，预先规定的准入规则漏判 1／3。 [实验协议](../../experimental/adaptive-reference-20261113/author-contrast-filmic-admission-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/author-contrast-filmic-admission-20261206-a/compare.png)

| Filmic JPEG | 两条关闭路径的整图误差 | 实际开启后的变化 |
| --- | ---: | --- |
| 复印室 | 0.057 RGB8 | 近中性色响应误差从 3.317 降到 3.031 RGB8，仍超过 3 |
| 客厅 | 0.125 RGB8 | 近中性色变化从预期的 106.3% 增至 127.7%，超过 125% 上限 |
| 人像 | 0.141 RGB8 | 左颊变化从 138.1% 回到 89.8%，完整过线。右颊误差从 1.610 升到 2.457 RGB8，仍在线内 |

客厅的直接路径和误用路径，在关闭时相对 RAW 答案的误差分别约为 0.501 和 0.517 RGB8，两者都略超关闭态原门槛。新增退化发生在近中性色的开启值和响应，所以漏判结论来自区域变化本身。已知使用默认 Sigmoid 的三张 JPEG，关闭态检查也全部放行，误差为 0.061、0.121 和 0.076 RGB8。其中客厅此前已因关闭态相对 RAW 的误差超线。

## 这项检查能确认什么

用于准入的计算只看同一 JPEG 在直接读取和反演往返后的未调色画面。即便两者接近，同一局部操作在反演出的亮度范围上也可能变化过大。本轮结论针对预先固定的 0.5 RGB8 准入线，继续分别保留实际改善和退化。任意 JPEG 仍需独立的曲线来源或与开启编辑相关的风险证据。

Filmic RGB 由 darktable 5.6.2 内置工作流启用，关闭、开启和原尺寸导出都使用同一模块记录。另核对了对应默认 Sigmoid 的原生曝光、相机色彩等已启用模块参数和处理顺序。评分输出分辨率均为长边 1024、参考强度 80%。准入阶段不读 RAW、人工区域或编辑真值。两种真实显影可产生相同类型的 JPEG，sRGB ICC 继续只说明最终编码色域。 [Filmic RGB 的原生说明](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/filmic-rgb/) · [上一轮同族曲线结果](2026-12-06-author-contrast-jpeg-curve.md)

这一结果结束使用关闭态误差单独决定是否反演的做法。下一步优先量化开启编辑后的不确定性是否能从普通像素测到，再和真实肤色及白墙的改色比较。已有已知曲线的校正仍作为开发对照。课程版、稳定版和独立验收门槛继续按原计划执行。

正序与反序分别耗时 115.36 和 115.70 秒。两遍各 3 张 JPEG 的解码像素、各 12 张合成结果和对照板一致，另从落盘像素复算 192 项区域读数，4 项工作台回归通过。 [测区数值与复验回执](2026-12-06-author-contrast-filmic-admission-evidence.json)

## 本机复现

沿用 [JPEG 曲线实验的环境与固定资料](2026-12-06-author-contrast-jpeg-curve.md#本机复现)。两个顺序使用新输出目录，第二遍添加 `--reverse`。RAW、原尺寸摄影 JPEG 和完整开发成片留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/probe_author_contrast_filmic_admission.py" $b $cli `
  "$b/author-contrast-equalizer-20261205-c" "$b/author-contrast-tone-inverse-20261206-b" `
  "$b/author-contrast-jpeg-curve-20261206-e" "$b/darktable-562-module-order-source/iop_order.c" `
  "$b/author-contrast-filmic-admission-repro"
~~~
