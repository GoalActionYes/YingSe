# 同一暖调跨场景迁移时，13 号对右墙过强、对脸颊偏弱

在雪景和室内人像的实际 RAW 上执行同一份作者色轮。新得到的室内开态提供了可以核对的标准成片。普通两图的 13 号在室内右侧墙面传出了预期变化的 **234%**，脸颊仅 **68%**。固定减半将两区降为 **117%** 和 **34%**。稳定 1.3、13 号与减半三种输出在两个方向均未完整通过。 [事前协议](2026-12-04-snow-wheel-cross-protocol.md) · [全部测区和数值](2026-12-04-snow-wheel-cross-evidence.json)

## 如何取得标准成片

沿用上轮雪景作者实际使用的色轮参数。室内另取 Terry 同一份 RAF 及其显影历史，先关闭 Terry 原有的 Color Zones。复制雪景的无用户蒙版色轮，把它作为室内历史中的唯一色彩平衡实例。开、关室内侧车相差一个启用字节。用原版 darktable 5.4.1 的 OpenCL 路径在室内 RAW 上重放，日志确认色轮在 Sigmoid 之前运算。未加入实例和加入后关闭的室内 PNG 逐像素一致。5.4.1 的室内关态对原归档 5.0.0 关态的误差为 0.055 RGB8，新流程以自身关态为准。室内、雪景两份原生开关的垂直梯度相关为 0.9965 和 0.9921。室内有 9,883／616,432 个关态内部像素新增通道端点，约 1.60%，低于 2% 线。原室内作者的独立处理和此前雪景前景保护失败仍保留。 [雪景原生快照](2026-12-04-snow-opencl.md) · [室内相机资料和冻结测区](2026-11-24-terry-opencl.md)

每次调色只输入另一场景的一张参考成片和目标的基准图。参考分别使用开、关态，软件强度固定 80%。标准成片用目标基准图与目标原生开态按同强度合成，只在导出回执写完后读取。室内开态是将这份已知参数用于另一张真实 RAW 的开发对照，不能代表室内作者原本会怎样调色。杯身和桌面随这项全局操作变色，是本轮应观察的正向变化。

## 实际出片

| 目标测区 | 13 号关态相对基准 | 开态相对标准成片 | 预期有意变化的实际投影 | 13 号减半后的投影 |
| --- | ---: | ---: | ---: | ---: |
| 室内左墙 | 17.02 | 14.38 | 188% | 94% |
| 室内右墙 | 19.09 | 19.44 | 234% | 117% |
| 室内脸颊 | 7.74 | 9.21 | 68% | 34% |
| 雪景前景雪 | 17.16 | 19.31 | 101% | 51% |

误差单位为 RGB8 平均绝对误差。脸颊的风格变化误差在正常 13 号为 2.90，减半后升至 5.42。雪景前景的实际增量接近预期，成片和标准仍差 19.31，关态原色已先偏离 17.16。该对照要求同时评估未开启暖调时的原色、各区域的风格增量，以及最终成片。只报告其中一项容易漏掉明显问题。33 条区域成绩无一同时达到全部本轮要求。保留这个新增的跨原片成片对照用于诊断。 [本机室内四态对照](../../outputs/adaptive-reference-20261113/snow-wheel-cross-bench-a/room/comparison.png) · [本机雪景四态对照](../../outputs/adaptive-reference-20261113/snow-wheel-cross-bench-a/snow/comparison.png)

## 复验和复现

两遍室内原生导出使用正序和反序，三张 PNG 对应哈希相同。两遍软件输出各有 20 张 PNG，逐件相同，HTTP 出片回执一致。独立从落盘图复算 33 条区域评分、两种原图开关位置、各目标 80% 合成及侧车开关的一字节差。已有工作台 4 项测试通过。两版正负参考均完成出片，同图逐像素保持。项目原调色模型保持现有权重。没有以开发对照代替独立图片、人工评价或视频验证。

沿用 [雪景显影的环境和盘符映射](2026-12-04-snow-opencl.md#验证与复现)，已归档室内原件、旧版出片与上轮雪景开关均保留本机。

~~~powershell
$base = 'V:/outputs/adaptive-reference-20261113'
$driver = 'V:/experimental/adaptive-reference-20261113/probe_snow_wheel_cross.py'
$python = 'V:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$base/playraw-sky-toggle-v1/runtime-5.4.1/bin/darktable-cli.exe"
$room = "$base/playraw-flash-room-intake-v1"
$donor = "$base/playraw-snow-authored-warmth-source"
$env:NO_PROXY = '127.0.0.1,localhost'
& $python $driver native $room $donor $cli "$base/snow-wheel-cross-native-new-a"
& $python $driver native $room $donor $cli "$base/snow-wheel-cross-native-new-b" --reverse
& $python $driver bench "$base/playraw-snow-opencl-verified-a" "$base/snow-wheel-cross-native-new-a" "$base/playraw-terry-opencl-v1/off/image.tif" "$base/snow-wheel-cross-bench-new-a"
& $python $driver bench "$base/playraw-snow-opencl-verified-a" "$base/snow-wheel-cross-native-new-b" "$base/playraw-terry-opencl-v1/off/image.tif" "$base/snow-wheel-cross-bench-new-b"
~~~
