# 按亮度变化的颜色增益改善风格响应，仍未通过跨场景对照

MIT 换灯房间的整图暖调响应从固定增益的 **51.8% 升至 107.9%**，成片误差从 1.56 降到 1.00 RGB8。Gros 暖灯人像左白幕误差也从 4.95 降到 3.68，仍超线。右脸颊由 2.99 退到 3.53，风格幅度只有 60.5%。两组换灯及两个公开编辑方向均未满足各自的完整门槛，结束这一固定增益路线。 [本机成片板](../../outputs/adaptive-reference-20261113/cone-tonal-gain-a/compare.png) · [事前协议](../../experimental/adaptive-reference-20261113/cone-tonal-gain-protocol.md)

## 为什么检验亮度

此前用全图固定三增益，Gros 冷灯参考在编码亮度 102–152 之间的像素，红通道平均比预期少 7.56 RGB8。在 153–203 之间平均只多 0.09 RGB8。MIT 换灯参考的同一中间档平均少 9.91，最亮档则多 11.55。这提供了待检验的依据。固定前后参考、棋盘拟合位置、工作色域、强度和原尺寸，改为让增益按每个像素原来的亮度在三个固定点之间连续变化。两种颜色坐标各与自己的固定增益比较。目标的预期成片与已有区域只用来计分。

## 哪些改善留下来，哪些仍超线

| 测量项 | 旧 CAT16 固定增益 | CAT16 随亮度变化 |
| --- | ---: | ---: |
| MIT 换灯目标、换灯参考，整图响应 | 51.8% | 107.9% |
| MIT 全组最大目标换灯残差，RGB8 | 1.53 | 3.09 |
| Gros 暖灯目标、冷灯参考，左白幕误差，RGB8 | 4.95 | 3.68 |
| 同组合，右脸颊误差，RGB8 | 2.99 | 3.53 |
| 同组合，右脸颊响应 | 48.8% | 60.5% |

四张实拍参考的棋盘留出误差在两种坐标下都降低。两个 REPID 公开编辑方向的 CAT16 参考留出从 5.27、5.94 降到 2.48、1.95 RGB8，跨人物成片的整图误差是 1.95、1.87，仍逊于已有三次拟合的 0.77、0.58。逐项测量进一步说明，参考拟合更精细时，目标不一定同时保住肤色和环境的原有光色。 [原固定增益结果](2026-12-04-cone-gain-look.md) · [本轮数值和证据](2026-12-04-cone-tonal-gain-evidence.json)

未经编辑的参考前后相同对照逐像素保持目标原图。正反两遍各 39.53 秒，20 张候选图、1 张对照板、2 份 JSON 共 23 件文件逐字节一致。独立复算了 12 次拟合和 92 条分区评分，4 项原评分测试通过。素材均已用于开发，本轮没有用封存照片、训练神经网络或更新软件。后续候选还须从普通两张图同时判定风格、肤色和浅色表面的变化，颜色增益的节点和正则至此固定收尾。

## 复验

复用上一轮的 `target-lamp-crossed-look-a`、`repid-replay-d` 及 `cone-gain-look-final-a` 的已核验本机结果，以原报告提供常量增益比较基线。原工作台及两版软件权重无需修改。环境见[上次复验说明](2026-12-04-cone-gain-look.md#复验与范围)。在同一环境从项目根目录运行以下命令，使用尚未创建的输出目录。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$root='experimental/adaptive-reference-20261113'
$py='.tools/adaptive-env/Scripts/python.exe'
& $py "$root/probe_cone_tonal_gain.py" $base "$base/cone-gain-look-final-a" "$base/cone-tonal-gain-repro-a"
& $py "$root/probe_cone_tonal_gain.py" $base "$base/cone-gain-look-final-a" "$base/cone-tonal-gain-repro-b" --reverse
~~~
