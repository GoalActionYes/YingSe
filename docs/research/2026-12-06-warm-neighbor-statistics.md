# 相邻像素统计只在无损参考上补出一次暖调

采用普通参考图和目标图，比较相邻颜色联合分布与只读颜色分布的控制。两个分支按同一条固定规则选择保留原图或重放既定暖调，全部输出原尺寸成片。相邻统计完整通过 1／14；控制、稳定 1.3、13 号和 13 号减半均为 0／14。相邻统计的 JPEG 正确项由 16／28 降到 14／28，并丢失 13 号的 12 项已通过检查。未获进入产品升级验证的候选。 [事前协议](../../experimental/adaptive-reference-20261113/warm-neighbor-statistics-protocol.md) · [数值与成片指纹](2026-12-06-warm-neighbor-statistics-evidence.json)

## 实际成片

| 参考来源 | 只读颜色分布，PNG／JPEG | 相邻像素，PNG／JPEG |
| --- | ---: | ---: |
| MIT 复印室 | 2／4、2／4 | 2／4、2／4 |
| Gros 人像 | 3／4、3／4 | 2／4、2／4 |
| Ambient6K 静物 | 8／12、7／12 | 9／12、6／12 |
| UW 屏幕补光 | 4／8、4／8 | 4／8、4／8 |
| 合计 | 17／28、16／28 | 17／28、14／28 |

- **Ambient6K 第一组 PNG。** 只读颜色分布时，换灯后的有意加暖被漏掉。纳入相邻像素后，开关四项均判对。换灯且未编辑的参考不再使目标肤色和亮近中性色偏离原色，13 号的相应误差为 14.34 和 11.22 RGB8。在明确加暖的参考下，固定暖调被完整重放。相邻分支的同组 JPEG 两个有意暖调均漏判。 [PNG 成片](../../outputs/adaptive-reference-20261113/warm-neighbor-statistics-20261206-a/ambient-0/png/compare.png) · [JPEG 成片](../../outputs/adaptive-reference-20261113/warm-neighbor-statistics-20261206-a/ambient-0/jpeg/compare.png)
- **UW 第二段 JPEG。** 四项均保持目标原色，暖屏关态浅色误差从 36.29 降到 0 RGB8。暖屏确实加暖时，目标肤色和浅色区的风格响应都为零，分别离预期 6.34 和 9.57 RGB8。说明保住原色的收益伴随风格丢失。 [本机成片](../../outputs/adaptive-reference-20261113/warm-neighbor-statistics-20261206-a/uw-zoom_video2/jpeg/compare.png)
- **MIT JPEG。** 实拍两档和有意暖调两档都判成开启，保留把现场光误当后期的反例。Gros 则有一次原能判对的 PNG 暖调被改判为关闭。 [复印室成片](../../outputs/adaptive-reference-20261113/warm-neighbor-statistics-20261206-a/mit/jpeg/compare.png) · [人像成片](../../outputs/adaptive-reference-20261113/warm-neighbor-statistics-20261206-a/gros/png/compare.png)

单一通过案例证明该组的邻接统计改变了正确档位选择。普通跨场景软件还需判断任意参考的调色意图和具体变化。这里的已知配方、四态控制、人工区域和开发来源不能作为普通参考的完整画质验证。加上旧相机噪声、JPEG 增广和阴影局部读数的结果，现有证据不足以继续在相同样片上改近邻尺度、压缩参数或分类器。先保留受保护的独立集。后续比较需要不同来源的方向证据，同时展示参考风格的真正迁移。 [旧 JPEG 增广](2026-12-04-warm-codec-training.md) · [阴影还原的局部反例](2026-12-06-phasr-shadow-chroma.md)

## 复现与复算

正反序分别用时 62.14 和 51.08 秒。每遍 112 张诊断成片、一张同图、14 张图板与三份 JSON，共 130 件逐字节一致。另用二维直方统计与欧氏距离复算 112 次判定，验证 112 张成片逐像素命中相应端点，从落盘图独立核对 168 项分区分灯测量。工作台四项回归通过。新方法未进产品；独立画质、真人评价和新版视频均未开始。图片、环境、完整渲染和运行清单保留本机。

~~~powershell
$root = (Get-Location).Path
$b = "$root/outputs/adaptive-reference-20261113"
$r = "$root/experimental/adaptive-reference-20261113"
$py = "$root/.tools/adaptive-env/Scripts/python.exe"
$env:PYTHONPATH = "$root;$r;$root/.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;$root/experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:USE_TF = '0'
$env:HF_HUB_OFFLINE = '1'
& $py -X utf8 "$r/probe_warm_neighbor_statistics.py" $b "$b/warm-neighbor-statistics-recheck-a"
& $py -X utf8 "$r/probe_warm_neighbor_statistics.py" $b "$b/warm-neighbor-statistics-recheck-b" --reverse
~~~
