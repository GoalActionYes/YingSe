# 局部限制额外增强，压住客厅近中性色过调

在普通 JPEG 的两条实际调色结果上，比较区域开启编辑前后的变化。只在目标低彩度区域出现额外增强时限制这部分变化。此前因误用显示曲线超线的客厅，近中性色响应从预期的 127.7% 回到 118.5%。量化后改动量相近的全图混合仍为 125.2%，略超 125% 原线。九个开发方向原已过线的区域无新增失败。 [事前协议](../../experimental/adaptive-reference-20261113/author-contrast-local-response-protocol.md) · [九组成片对照](../../outputs/adaptive-reference-20261113/author-contrast-local-response-20261206-c/compare.png)

| 客厅 Filmic JPEG | 近中性色风格响应 | 近中性色响应误差 | 应改色区响应误差 |
| --- | ---: | ---: | ---: |
| 直接调色 | 106.3% | 0.604 RGB8 | 1.655 RGB8 |
| 误用 Sigmoid 反演 | 127.7% | 1.911 RGB8 | 1.690 RGB8 |
| 量化改动量匹配的全图混合 | 125.2% | 1.766 RGB8 | 1.473 RGB8 |
| 局部限制 | 118.5% | 1.290 RGB8 | 1.355 RGB8 |

局部限制实际只改动客厅 7.13% 的像素，相对反演路径的全图平均改动为 0.144 RGB8。全图对照改动为 0.147 RGB8。客厅局部恢复到原门槛，关闭态整图误差仍为 0.517 RGB8，因此它依旧未完整通过。Filmic 人像的左颊改善逐像素保留，默认曲线复印室完全沿用反演输出。九个方向的完整通过数保持 6／9。

## 控制与复验

从直接调色与反演的流程各取关闭、开启帧，以开减关得到两条响应。低彩度位置从未调色 JPEG 计算，参考限定为当前已知的局部对比度操作。原始 RAW 和离线区域只在生成候选后用于评分。候选沿用反演关闭图、80% 参考强度、原有的 3 RGB8 和 75%–125% 线。低彩度范围外逐像素沿用反演路径。同图恒等、两条响应相同和高饱和负例通过。

初次控制按浮点改动量匹配，量化落盘后全图混合只有 0.051 RGB8。补充控制根据已经生成的像素匹配落盘总改动量，未重选局部算法或门槛。局部输出与首次逐件一致。补充控制的正序、反序耗时 30.92 和 29.72 秒，成片、对照图和区域数值一致。另核对 36 份落盘出片、独立复算 400 项区域结果，4 项工作台回归通过。 [各测区数值与复验](2026-12-06-author-contrast-local-response-evidence.json)

此处已验证了可运行的局部约束及其量化后的实际收益。接下来优先用未参与本轮开发的场景检验低彩度保护会不会压掉本来要改变的区域，同时从普通参考生成可比较的两条响应。当前有真实作者操作作为已知输入，跨场景自动调色与整段视频还没有得到验收结果。 [误用显示曲线的上一轮对照](2026-12-06-author-contrast-filmic-admission.md)

## 本机复现

沿用 [Filmic JPEG 实验的运行环境与已校验出片](2026-12-06-author-contrast-filmic-admission.md#本机复现)。两遍各用新的输出目录，第二次加 `--reverse`。媒体和完整生成结果留本机。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_author_contrast_local_response.py" `
  "$b/author-contrast-filmic-admission-20261206-a" "$b/author-contrast-jpeg-curve-20261206-e" `
  "$b/author-contrast-equalizer-20261205-c" "$b/author-contrast-local-response-repro"
~~~
