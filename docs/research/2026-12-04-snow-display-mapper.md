# 统一明暗映射减轻了墙面过调，进一步削弱了肤色响应

在原生雪景暖调的开发对照中，只把雪景的 AgX 换成室内目标同款 Sigmoid，并保持室内原图及暖调标准成片。右墙响应从预期变化的 **234%** 降为 **137%**，脸颊从 **68%** 降到 **48%**。左墙响应进入 75%–125% 区间，但关态与开态成片误差都增加。结束直接统一参考显影曲线的固定做法。 [事前协议](2026-12-04-snow-display-mapper-protocol.md) · [全部区域及哈希](2026-12-04-snow-display-mapper-evidence.json)

## 控制与出片

雪景两份侧车继续只用一字节控制作者暖调的开启，保留曝光、白平衡、其它编辑和原 RAW。关闭 AgX 的最终实例，复制此前室内显影的 Sigmoid 参数。运行日志显示单独启用的暖调色轮仍在末端明暗映射之前，且两个新参考均实际使用 GPU 去马赛克。原 AgX 和共用 Sigmoid 的关态参考梯度相关为 0.99620，平均颜色差为 3.18 RGB8。各自开、关状态从 AgX 换到 Sigmoid 后，在原有效范围内均无新增端点。共用 Sigmoid 的暖调开关自身在 1,444,825 个有效像素中新增 141 个端点。 [旧原生雪景及文件身份](2026-12-04-snow-opencl.md) · [室内同款标准成片](2026-12-04-snow-wheel-cross.md)

实际工作台仅输入目标图和每张参考，强度 80%。以下按原、共用两种参考显影顺序列出 13 号结果。目标原片、标准成片和测区按既有哈希冻结，未用于拟合。

| 室内测区 | 关态相对原图误差 | 开态相对标准误差 | 风格增量误差 | 风格投影 |
| --- | ---: | ---: | ---: | ---: |
| 左墙 | 17.02 → 17.89 | 14.38 → 15.43 | 4.82 → 3.03 | 188% → 123% |
| 右墙 | 19.09 → 22.80 | 19.44 → 19.54 | 6.30 → 4.41 | 234% → 137% |
| 脸颊 | 7.74 → 8.02 | 9.21 → 10.70 | 2.90 → 4.64 | 68% → 48% |

颜色误差为 RGB8 MAE。共用 Sigmoid 后，脸颊和整图风格传递更弱，桌面开态误差 17.93 → 19.22，也超过既定退化线。各区完整通过数仍为零。由此确认，同一操作在实拍的跨场景迁移中会受参考的末端显影影响，但统一显影无法同时修复这组目标的墙面与脸颊。开发回归保留两套参考及同一目标答案。后续候选需要在墙和脸颊同时改善，保持整图和桌面误差在原限制内。 [本机成片对照](../../outputs/adaptive-reference-20261113/snow-display-mapper-bench-a/comparison.png)

## 核验与复现

两遍正反序原生显影的 2 张 PNG 和侧车一一匹配，GPU 设备日志均有效。两遍正常软件输出的 4 张 PNG 含同图保持和对照图，逐文件一致，导出回执一致。独立从落盘图重算了新旧配置全部 12 条区域记录，包括关态、开态偏差和风格投影。现有工作台 4 项测试通过。研究资料和真实成片留本机，模型没有重新训练。

使用 [旧同款跨场景实验](2026-12-04-snow-wheel-cross.md#复验和复现) 的环境、V 盘映射和本机 5.4.1。室内原片开关、原雪景显影和软件基线均使用已验证的首次归档。此处复现目录使用新的后缀。

~~~powershell
$base = 'V:/outputs/adaptive-reference-20261113'
$driver = 'V:/experimental/adaptive-reference-20261113/probe_snow_display_mapper.py'
$python = 'V:/.tools/adaptive-env/Scripts/python.exe'
$cli = "$base/playraw-sky-toggle-v1/runtime-5.4.1/bin/darktable-cli.exe"
$source = "$base/playraw-snow-authored-warmth-source"
$room = "$base/playraw-flash-room-intake-v1/terry.xmp"
$original = "$base/playraw-snow-opencl-verified-a"
$env:NO_PROXY = '127.0.0.1,localhost'
& $python $driver native $source $room $cli $original "$base/snow-display-mapper-native-new-a"
& $python $driver native $source $room $cli $original "$base/snow-display-mapper-native-new-b" --reverse
& $python $driver bench "$base/snow-display-mapper-native-new-a" "$base/snow-wheel-cross-native-a" "$base/snow-wheel-cross-bench-a" "$base/snow-display-mapper-bench-new"
~~~
