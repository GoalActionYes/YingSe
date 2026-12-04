# 场景线性仿射重放未取得跨场景画质优势

在相同参考训练像素、同一仿射模型及共同显示编码上比较拟合位置。末端显示编码前拟合，使室内脸颊误差从 **1.30 降至 0.98 RGB8**，墙面风格响应仍低于 75%。反向重放雪景时，天空误差从 **1.73 升至 10.14 RGB8**。线性域两个方向均未完整达标，结束本轮固定线性仿射拟合。 [事前协议](2026-12-04-snow-scene-linear-fit-protocol.md) · [全部成绩和哈希](2026-12-04-snow-scene-linear-fit-evidence.json)

## 比较条件

沿用雪景和室内已有原始素材、5.4.1 运行时、作者同一色轮及开关标识。为取得显示映射前的数据，关掉雪景 AgX、室内 Sigmoid 及室内稍后处理的 bilat。GPU 原生保存 32 位浮点线性 Rec.709 EXR，日志验证末端模块不参与、两组色轮开关正确。显示编码前、后分别拟合同一组参考前后像素，两臂最终使用同一简化显示压缩和 sRGB 编码。目标开态只用于保存预测后的离线评分。首跑校验按旧版导出预期了 D50。核对 5.4.1 对内置线性 Rec.709 的标记后，改为核查 D65 并追加 EXR 各彩色通道的 float32 类型验证。完整复跑仍用原来的显影、参数和门槛。 [darktable 5.4.1 EXR 实现](https://github.com/darktable-org/darktable/blob/release-5.4.1/src/imageio/format/exr.cc#L139-L201)

| 实际目标区域 | 显示编码后拟合误差 | 显示编码前拟合误差 | 风格幅度，编码后 → 编码前 |
| --- | ---: | ---: | ---: |
| 室内左墙 | 2.53 | 2.26 | 44% → 59% |
| 室内右墙 | 1.85 | 2.19 | 51% → 58% |
| 室内脸颊 | 1.30 | 0.98 | 95% → 110% |
| 雪景前景雪 | 0.68 | 1.76 | 110% → 120% |
| 雪景天空 | 1.73 | 10.14 | 83% → 222% |

误差单位为 RGB8 MAE。显示编码后拟合的一个雪景方向通过该受控重放的全部测区。两个方向均提供参考编辑前后数据，因此这些结果用于判断拟合空间，普通两图自动迁移仍须另测。无编辑的恒等对照逐像素保持。原测区和整图端点统计均保留。 [本机室内成片](../../outputs/adaptive-reference-20261113/snow-scene-linear-fit-results-a/room/comparison.png) · [本机雪景成片](../../outputs/adaptive-reference-20261113/snow-scene-linear-fit-results-a/snow/comparison.png)

## 反例与下一次投入

复算天空时，抽样线性亮度均低于室内参考训练像素的第 99 百分位。事后进一步用两项归一化颜色坐标比较，6,300 个抽样天空像素到室内训练样本的最近颜色距离均超过室内同源对照的第 95 百分位。这个结果描述了天空与室内训练样本的色度分布差异，天空的错误仍可能同时受到仿射模型表达的限制。此处保留天空作为检查参考中缺少对应颜色时会不会过调的开发反例。若再次验证线性空间方法，需有新的颜色支持或不同的可验证映射能力。当前照片、原型结果均未进入模型升级或独立验收。

## 验证和复现

两遍正反序完成 4 份 EXR，解码浮点像素逐值一致。两遍各 10 张 PNG 及评估回执逐件一致，独立复算 22 条测区记录和色度覆盖诊断。已有工作台 4 项测试通过。复用 [已核对原生显影流程](2026-12-04-snow-wheel-cross.md#复验和复现) 的依赖、V 盘映射和既有素材。建议固定两类 BLAS 与 OpenMP 线程数，使用新的输出目录。

~~~powershell
$base = 'V:/outputs/adaptive-reference-20261113'
$driver = 'V:/experimental/adaptive-reference-20261113/probe_snow_scene_linear_fit.py'
$python = 'V:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$base/playraw-sky-toggle-v1/runtime-5.4.1/bin/darktable-cli.exe"
$snow = "$base/playraw-snow-authored-warmth-source"
$room = "$base/playraw-flash-room-intake-v1"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& $python $driver native $cli $snow $room "$base/snow-scene-linear-native-new-a"
& $python $driver native $cli $snow $room "$base/snow-scene-linear-native-new-b" --reverse
& $python $driver evaluate "$base/snow-scene-linear-native-new-a" "$base/snow-scene-linear-results-new-a"
& $python $driver evaluate "$base/snow-scene-linear-native-new-b" "$base/snow-scene-linear-results-new-b"
~~~
