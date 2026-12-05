# 提高 PNG 位深后，浅色和肤色仍未过线

对同一个已核验作者的多尺度对比度操作，把原尺寸目标 PNG 从 8 位换成 16 位。三个案例在关闭操作时的整图误差从 0.036–0.039 降到 0.002–0.006 RGB8。开启操作后，两档都只有客厅通过全部有效项目。复印室浅色物体仍改得过强，人像左颊变化仍约为预期的 160%。在这些案例中，提高 SDR sRGB 位深可以减少基础往返误差，无法纠正主要的局部对比度问题。结束此位深路线。 [事前协议](../../experimental/adaptive-reference-20261113/author-contrast-precision-protocol.md) · [本机出片对照](../../outputs/adaptive-reference-20261113/author-contrast-precision-20261205-b/compare.png)

| 开启相同作者操作后 | 8 位原尺寸输入 | 16 位原尺寸输入 | 结果 |
| --- | ---: | ---: | --- |
| 复印室浅色区误差 | 7.791 RGB8 | 7.788 RGB8 | 均超过 3 RGB8，近中性色也仍超线 |
| 客厅应改色区响应误差 | 2.216 RGB8 | 2.214 RGB8 | 均通过全部有效项目 |
| 人像左颊风格幅度 | 159.89% | 159.91% | 均超过 125%，尽管这一测区的绝对误差低于 3 RGB8 |

## 控制与适用范围

两档输入均由同一目标 RAW 的关闭态生成，实际尺寸为 6020 × 4024 或 4024 × 6026。直接把原尺寸 PNG 交给 darktable 5.6.2，两档会走相同的颜色模块序列，输出统一为长边 1024，再以同一目标原图做 80% 强度合成。目标 RAW 的开关结果只参与离线评分。

当前两档都直接读原生输出，保持 ICC。不经上一轮 8 位的规范化重存，匹配实验的 8 位评分与上轮存在微小差别，逐区 MAE 最大差约 0.0093 RGB8，三个完整通过判定相同。第一遍渲染保留在本机，原脚本按 ICC 文件完整哈希比较，遇到创建时间不同而中止。复验只在计算色彩配置身份时忽略 ICC 头规定的时间字段，继续比较全部色彩数据。PNG 原件保持不变。 [ICC 规范表 17](https://www.color.org/specifications/ICC.1-2022-05.pdf#page=33) · [darktable 的 16 位读入实现](https://raw.githubusercontent.com/darktable-org/darktable/release-5.6.2/src/imageio/imageio_png.c)

三个原生 RAW 的日志都显示在对比度均衡器之后调用 `sigmoid`。PNG 重放输入已经包含这道显示亮度映射，重放时不再调用它。处理顺序可以改变局部对比度和高光，属于值得区分的另一个变量。目前还不能据此归因。后续只有在同一目标上能明确区分这项顺序与其他显影步骤，并有办法把可测收益用于普通双图时，才值得扩展这条路线。 [darktable 的 sigmoid 说明](https://docs.darktable.org/usermanual/development/en/module-reference/processing-modules/sigmoid/)

本轮属于已知编辑的开发诊断。普通双图推断没有获得新的通过案例。默认软件和权重继续沿用现有版本，独立自然评价和视频验证仍需候选达到图片画质门槛后开展。 [上一轮尺寸比较](2026-12-05-author-contrast-resolution.md)

## 复验和复现

正序与反序分别耗时 186.25 秒和 178.81 秒。两遍各 24 个规范化出片和合成成片逐件一致，最终对照图一致。另从落盘像素复算 204 项区域误差和 112 项风格幅度，4 项工作台回归通过。两遍的原尺寸输入仍保留各自文件指纹。 [复验摘要和区域数值](2026-12-05-author-contrast-precision-evidence.json)

沿用上一轮的已校验 RAW 开关、作者归档和评分环境。分别使用全新输出目录，第二次加 `--reverse`。媒体、已知编辑配置和完整日志留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/probe_author_contrast_precision.py" $b $cli `
  "$b/author-contrast-equalizer-20261205-c" "$b/author-contrast-resolution-20261205-a" `
  "$b/author-contrast-precision-repro-a"
~~~
