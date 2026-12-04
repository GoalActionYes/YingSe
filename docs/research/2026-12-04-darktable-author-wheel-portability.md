# 一项已知作者色彩平衡在普通室内图上的重放

从两张作者发布 JPEG 取出两份 RGB 色彩平衡参数，在另一拍摄场景的普通 sRGB 室内人像上执行。两种状态及其差值均通过此次开发门槛，关闭态与输入逐像素一致。用同一套源色轮开关成片和同一目标走 13 号，普通双图和固定减半均未通过。 [目标成片对照](../../outputs/adaptive-reference-20261113/darktable-author-wheel-20261204-c/target-compare.png) · [冻结协议](../../experimental/adaptive-reference-20261113/darktable-author-wheel-portability-protocol.md)

## 这项调整解释了多少实际风格

两份发布记录的色彩平衡都是版本 5、无用户蒙版且混合设置相同。保持较晚版的其他处理、镜头参数和同源 RAW，只换较早版的色彩平衡。这个单项改动重放了实际发布变化整图约 53.1% 的幅度。左右脸颊分别约为 38.2% 和 51.4%，浅衣袖的变化方向也未重现。完整发布风格还受到其他显影选择影响。这个结果限定后续可以将单项参数用于哪一部分风格。 [源人像单项隔离](../../outputs/adaptive-reference-20261113/darktable-author-wheel-20261204-c/source-compare.png) · [源成片坐标校准](2026-12-04-darktable-lens-replay.md)

## 跨到室内目标后

另一张室内照片用同一软件和相同默认显影分别应用两份设置，得到原生 RAW 对照。在用普通 sRGB 图的重放臂，运行时只读目标 PNG 和 JPEG 所携带的色轮参数。RAW 原片用于构建受控标准和隔离参考编辑，原生目标成片没有用于普通图重放或映色推理。两种输出都按 80% 与同一原图合成。 [RGB 色彩平衡原工具边界](https://docs.darktable.org/usermanual/5.6/en/module-reference/processing-modules/color-balance-rgb/)

| 目标测区 | 重放的两版变化误差 | 重放保留幅度 | 13 号的两版变化误差 | 13 号保留幅度 |
| --- | ---: | ---: | ---: | ---: |
| 整图 | 1.28 | 90.1% | 5.88 | 47.3% |
| 左脸颊 | 1.65 | 114.5% | 2.33 | 88.3% |
| 右脸颊 | 1.65 | 84.6% | 7.80 | 18.9% |
| 浅墙 | 1.11 | 82.2% | 11.08 | −4.4% |
| 中性色 | 1.45 | 81.9% | 8.78 | 23.9% |

误差为 RGB8 平均绝对差，幅度为沿原生差分方向的投影。13 号在浅墙上的绝对成片误差分别为 46.47 和 35.40，普通图重放为 1.10 和 0.27。减半也未恢复该区域的变化方向。关闭态逐像素保持和端点检查均已覆盖。本轮验证一项明确的外部调色参数可以在普通图上执行。对没有可用记录的参考如何判断意图、对不可靠记录如何拒绝，以及更多独立素材上的自然度，仍待验证。未将方法接入产品默认入口。

## 复现和校验

首轮流程把既有室内人像宽高写反，确认实际和登记图均为 683 × 1024 后修正。该轮已生成的源图和三张原生目标图与复跑对应文件相同。正序与逆序评分一致，七张原生渲染标准图、两张工作台成片和两张图板逐文件相同。另从落盘图重新核算各区关闭态、预期两版和实际增量。原片、完整成片、参数历史和环境留本机。 [成绩与输入回执](2026-12-04-darktable-author-wheel-portability-evidence.json)

沿用 [5.6.2 复现环境](2026-12-04-darktable-author-version-replay.md#复现与复核) 与 13 号现有工作台权重，每遍使用新的空输出目录。逆序时加 `--reverse`。

```powershell
$base='W:/outputs/adaptive-reference-20261113'
$driver='W:/experimental/adaptive-reference-20261113/probe_darktable_author_wheel_portability.py'
$cli="$base/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& W:/.tools/adaptive-env/Scripts/python.exe $driver $base $cli "$base/darktable-author-wheel-repro"
```
