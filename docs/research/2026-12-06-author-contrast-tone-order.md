# 亮度映射的顺序解释了两处局部对比度偏差

同一份 RAW、同一组作者参数，把局部对比度调整移到显示亮度映射之后，复现了原尺寸 PNG 的两处失败。复印室浅色区的变化与 PNG 完全一致，人像左颊与 PNG 的变化误差只有 0.0066 RGB8。两项均超过事先规定的 75% 解释比例。此结论适用于本次多尺度操作及这套已知显影流程。 [实验协议](../../experimental/adaptive-reference-20261113/author-contrast-tone-order-protocol.md) · [三组成片对照](../../outputs/adaptive-reference-20261113/author-contrast-tone-order-20261206-b/compare.png)

| 对照区域 | PNG 与原序 RAW 的响应差 | PNG 与改序 RAW 的响应差 | 顺序解释比例 |
| --- | ---: | ---: | ---: |
| 复印室浅色 | 7.7884 RGB8 | 0.0000 RGB8 | 100% |
| 人像左颊 | 2.7579 RGB8 | 0.0066 RGB8 | 99.76% |
| 客厅应改色区 | 2.2139 RGB8 | 0.0066 RGB8 | 99.70% |

表中比较的是从关闭到开启局部对比度时的颜色变化。改序以后，复印室浅色的响应仍超过 3 RGB8 原门槛，人像左颊的变化仍约为预期的 160%，所以改序 RAW 与普通 PNG 都只在客厅完整过线。这一步是在 RAW 中复现 PNG 偏差的原因。它尚未给普通图片提供校正功能。

## 控制与验证

三个目标都用同一 darktable 5.6.2，保持已核验的作者对比度均衡器参数、其他处理步骤、原像素尺度、长边 1024 的导出和映色 80% 合成。原顺序重新输出的开关成片逐像素复现基线。两种顺序的关闭态也逐像素一致。打开时，流程日志显示只有对比度均衡器和 `sigmoid` 交换先后，其他启用模块及输入尺寸一致。

首次控制核查发现，显式使用旧模块表时，改序组还把输出色彩转换挪到了缩放之前。该遍停止评分并保留。两臂改用与原生记录一致的 v5.0 RAW 模块表后，按原协议重做正反序。发布源码文件为 97,850 字节，SHA-256 为 `786e99c941050a5b9c9d0a301c9f97ac1e43472466fae210fe4ca72d7beeef3b`，按源码 GPL-3.0-or-later 许可在本机核对。仓库只提交解析和控制程序。 [darktable 5.6.2 模块表及许可](https://raw.githubusercontent.com/darktable-org/darktable/release-5.6.2/src/common/iop_order.c) · [原尺寸 16 位对照](2026-12-05-author-contrast-precision.md)

## 与普通双图的差距

发布 PNG 已带显示映射，所以重放同一个局部对比度模块之前，像素所在的明暗范围已经变了。下一项只值得验证有明确输入依据的校正。先在已知显示曲线的条件下检查能否从普通 PNG 近似恢复编辑所需的亮度关系，再用不同显影曲线和没有可靠线索的输入检查退化。普通用户的参考算法还需要判断有意编辑及应影响的区域。当前证据不足以把已知曲线套到任意 JPEG 或接入默认软件，原有自然度、保色和视频验收保持。

正序耗时 76.53 秒，反序耗时 123.62 秒，均在每遍 6 分钟预算内。两遍的出片回执和对照板一致。另从成片逐件核对 30 个文件、重算 34 项区域响应差和解释比例。4 项工作台回归通过。 [复验回执与各测区结果](2026-12-06-author-contrast-tone-order-evidence.json)

## 本机复现

从固定 darktable 发布源码取得上述单文件并核验指纹，放在本机实验输出目录。沿用原尺寸比较的 Python 环境、三组目标及作者参数。两遍使用全新输出目录，第二遍添加 `--reverse`。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/probe_author_contrast_tone_order.py" $b $cli `
  "$b/author-contrast-equalizer-20261205-c" "$b/author-contrast-precision-20261205-b" `
  "$b/darktable-562-module-order-source/iop_order.c" "$b/author-contrast-tone-order-repro"
~~~
