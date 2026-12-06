# 通道边缘错位未能恢复真实的选择性调色

真实换灯会改变照片颜色，但未必改变同一条物体边缘上的 RGB 相对位置。有意改色可能改变这些通道关系。本轮用固定的中心差分测量这个线索，以三间 SyncLight 实拍房拟合，另两间房与 MIT 的两间房均按原始内容留出。两套方法都只读当前参考图，唯一主要差异是是否加入沿测量轴位移后的通道相关性。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-cross-channel-edge-protocol.md) · [镜头色差检测文献](https://www.sciencedirect.com/science/article/abs/pii/S1047320321001954) · [本机成片](../../outputs/adaptive-reference-20261113/equalizer-cross-channel-edge-20261206-a/compare.png)

| 留出参考 | 方法 | 12 个编辑状态的识别正确数 | 4 张未编辑参考误触发 | 4 张草叶参考识别正确 |
| --- | --- | ---: | ---: | ---: |
| MIT PNG | 同位置 | 4 | 2 | 0 |
| MIT PNG | 加相对位移 | 4 | 0 | 0 |
| MIT JPEG 95 | 同位置 | 4 | 2 | 0 |
| MIT JPEG 95 | 加相对位移 | 5 | 0 | 1 |
| SyncLight PNG | 同位置 | 5 | 4 | 4 |
| SyncLight PNG | 加相对位移 | 6 | 2 | 4 |
| SyncLight JPEG 95 | 同位置 | 3 | 2 | 0 |
| SyncLight JPEG 95 | 加相对位移 | 4 | 2 | 2 |

MIT 两种格式的四个已知可重放草叶方向均完整通过 0／4。加位移的分支把 MIT 的未编辑参考都判正确，PNG 开态也全部按未编辑处理。客厅 0 使用复印室 0 的草叶参考时，目标应改色区完整保持原图，编辑增量误差为 4.15 RGB8。两条方法在同一批雪地设置下通过的四个客厅方向均是近乎无需改色的保色情况。

唯一识别出的 MIT 草叶参考是客厅 0 的 JPEG 95。它用于复印室两档时，应改区保住了预期方向的 53.3% 和 56.0%，分别差 1.66 和 4.69 RGB8。第一档区域误差低于 3，风格幅度仍低于 75%。这两个方向此前已知编辑下也未完整重放，不能用来解释四个客厅正例。雪地弱信号用例中，复印室 4 的 13.23 RGB8 预期变化仍完全漏传。 [结构化数据和结果身份](2026-12-06-equalizer-cross-channel-edge-evidence.json) · [四个可重放的正例](2026-12-05-equalizer-single-reference-recognition.md)

## 复核和路线决定

合成正控能读出人为加入的 1 像素红通道偏移。最初误把完好通道的有符号滞后当成数学上一定为零，边缘选择与两侧能量差可产生微量不对称，前置正控因此在任何实拍出片前退出。完成修正后，两次用时 123.17 和 123.31 秒，96 张成片及对照图逐字节一致。两份机器回执逐字节一致。另重核所有分类的最大得分，并从落盘输出独立复算 336 项区域误差与可测风格方向。重新生成的所有已知重放端点逐像素复现旧结果，4 个同图目标检查保留原色，4 项已有评分工作台测试通过。

停止把当前读数用作编辑识别条件。证据说明它能减少这一批的误触发，不能提供新方向所需的编辑信息。仍可保留明确成片作为验证边界。再次启动分类前，应先有不同于颜色占比、局部差分或通道相关性的可靠信息来源。正式独立集、真人评估与视频未用于这一轮开发筛查，当前软件沿用旧版本。

## 本机复现

沿用[明暗分层实验的本机环境](2026-12-06-rank-conditioned-log-chroma.md#本机复现)及[现有 SyncLight 和 MIT 的冻结输入](2026-12-05-equalizer-matched-light-recognition.md#本机复现)。在仓库根目录启动，使用不同的新目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$research/probe_equalizer_cross_channel_edge.py" $base "$base/equalizer-cross-channel-edge-repro-a"
& $py -X utf8 "$research/probe_equalizer_cross_channel_edge.py" $base "$base/equalizer-cross-channel-edge-repro-b" --reverse
~~~
