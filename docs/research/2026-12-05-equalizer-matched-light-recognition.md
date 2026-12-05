# 从参考特征扣除真实换灯方向，误报减少但仍不能识别有效调色

针对上轮单张参考将所有状态误判为同一编辑的问题，使用 SyncLight 本机五间房的实拍：同机位环境光与单灯两份 RAW，各自应用已核验的草叶／雪地作者设置或保留未编辑。以三间房的 18 张图拟合，用两间房的 12 张图验证，并另测完全没有参与拟合的 MIT 两间房。两臂使用同一批照片、特征和冻结重放。候选只比对照多一步，从识别特征里投影掉训练中观测到的换灯方向。推理只读一张普通参考成片。 [事前协议](../../experimental/adaptive-reference-20261113/equalizer-matched-light-recognition-protocol.md) · [SyncLight 采集与许可](https://color.cvc.uab.cat/synclight/dataset/) · [原作者操作](2026-12-05-darktable-author-color-equalizer.md)

## 识别结果与实际输出

| 整组留出的检查 | 全特征 | 去除换灯方向 |
| --- | ---: | ---: |
| SyncLight 两房间，正确类别 | 5／12 | 5／12 |
| SyncLight 两房间，未编辑误触发 | 4／4 | 2／4 |
| MIT 两房间，正确类别 | 4／12 | 4／12 |
| MIT 两房间，未编辑误触发 | 4／4 | 2／4 |
| MIT 草叶设置可测出片，完整通过 | 0／8 | 0／8 |

在 SyncLight 留出组，去除换灯方向后，多认对两张未编辑参考，同时少认对两张草叶参考。场景 35 的环境光雪地开态没有任何像素达到 3 RGB8，仍按已冻结的标签单列，误报和可测风格是否过线分开判断。在 MIT，扣除换灯方向后，两档客厅全部被判为未编辑，两档复印室全部被判为雪地。每一档的三种编辑状态仍被判成同一类。八个草叶出片方向的参考开关差均为零。 [出片对照](../../outputs/adaptive-reference-20261113/equalizer-matched-light-20261205-a/compare.png)

冻结重放器来自另外三张作者照片。它没有使用训练用的 SyncLight 成片或任何 MIT 原生答案重新拟合。给定正确草叶类型时，既有结果仍有四个客厅方向过线，而另一半复印室方向仍不足。外部映射的一个草叶参考仍有 4.95 RGB8 校准误差。这个诊断可分别判断误触发与渲染上限，当前两种识别均未满足扩大筛查条件。 [既有给定类型的出片](2026-12-05-equalizer-single-reference-recognition.md)

## 停止范围与后续证据

训练照片中，同一真实编辑随灯光计算出的特征变化在投影后显著变弱。草叶编辑在六个训练拍摄状态保留的特征差平方和为原先的 **6.8%–75.1%**，雪地为 **0.86%–86.7%**。这些百分比衡量的是分类输入的特征差，不能当作成片的色彩变化量。当前描述下，照明与后期编辑的变化落在部分相同的方向；简单扣除真实换灯无法同时提高正确率与风格。停止继续微调这些颜色分布特征上的固定近邻或线性投影。若接着做自动识别，优先验证具有独立依据的新输入信号，冻结既有渲染器和全套正负例。尚无通过完整验收的软件候选。

## 本机复现

使用已归档的 SyncLight RAW、固定作者原生设置及既有 darktable 5.6.2 环境。每个渲染作业使用隔离的配置和缓存。训练组的灯档配对只用于估计投影，留出组只参与分类和出片评分。原生正反序分别为 62.12 和 64.30 秒，识别渲染正反序分别为 34.91 和 32.31 秒。两遍的 30 张原生 PNG 和回执一致，49 张出片及图板 PNG 与主报告一致。另用 QR 重建训练投影，复核 48 项分类决策以及 408 项区域误差和 96 项有效风格投影。四项既有工作台测试通过。 [区域细节、误报和文件哈希](2026-12-05-equalizer-matched-light-recognition-evidence.json)

按[现有依赖和绝对 ASCII 路径](2026-12-05-equalizer-crossed-capture.md#本机复现)复现。两个准备输出目录与两个推理输出目录均使用新路径。

~~~powershell
$r = 'Q:/experimental/adaptive-reference-20261113'
$b = 'Q:/outputs/adaptive-reference-20261113'
$py = 'Q:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$b/darktable-562-author-runtime/unpacked/app/bin/darktable-cli.exe"
& $py -X utf8 "$r/prepare_equalizer_matched_lighting.py" $b $cli "$b/equalizer-matched-light-native-replay-a"
& $py -X utf8 "$r/prepare_equalizer_matched_lighting.py" $b $cli "$b/equalizer-matched-light-native-replay-b" --reverse
& $py -X utf8 "$r/probe_equalizer_matched_lighting.py" $b "$b/equalizer-matched-light-native-replay-a" "$b/equalizer-matched-light-replay-a"
& $py -X utf8 "$r/probe_equalizer_matched_lighting.py" $b "$b/equalizer-matched-light-native-replay-a" "$b/equalizer-matched-light-replay-b" --reverse
~~~
