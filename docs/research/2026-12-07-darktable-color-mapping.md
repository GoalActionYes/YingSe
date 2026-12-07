# darktable 原生颜色映射的同素材人像对照

## 事前协议

映色在与剪映暖调相近时，跨场景青光参考让目标双颊额外偏冷。本轮检验 darktable 5.6.2 原生颜色映射的整图颜色簇与直方图，在同一人像上能否同时传递暖调并保住脸颊和浅色背景。固定一次参数，沿用前次剪映对照的原片和参考。 [前次同素材对照](2026-12-07-current-course-vs-jianying.md) · [原生模块说明](https://docs.darktable.org/usermanual/5.6/en/module-reference/processing-modules/color-mapping/)

- 目标使用视频第 1 秒的已核对原色 PNG，参考用原青光 PNG 和在同一参考上加暖的 PNG。两个目标本机副本逐字节相同。darktable 使用隔离配置。仅使用原生颜色映射的默认簇数、色彩主导和直方图参数。两种参考各获取一次颜色簇，再给相应目标获取颜色簇。
- 从 XMP 还原实际原生参数，用同一 darktable CLI 导出 sRGB PNG。首次导出旁路和两份色彩映射。旁路与输入的固定测区 R−B 差需要低于 2 RGB8，输出尺寸需要一致。另保存同一 sidecar 的第二次出片，按解码像素检查复现。
- 沿用左右脸颊、左右浅色背景的固定测区。先核对两参考间的双颊暖向响应是否在剪映原生预览的 10.47 ± 2 RGB8。该幅度达标的同时，双颊原色冷向损失至多为映色满强度读数 35.21 的 75%，左右浅背景冷向变化不超过映色基准，保护区不得新增超过一个百分点的高光剪切。单例用于判断是否继续，正式画质要求仍按原标准。固定参数，保留反例。
- 预算 20 分钟，包含正常桌面取色、CLI 出片和数值复算。若暖调和偏色不能兼顾，保留日志及成片，结束该默认配置的晋级。参考和真人输出保留本机。

## 同帧结果

darktable 默认设置把加暖参考的颜色变化更强地传到了脸上，同时会在青光参考下让脸颊变得更冷。两侧浅背景的冷偏低于映色，对肤色的冷偏却高于映色。两个保护区域要分别验收。 [三款本机同帧对照](../../outputs/adaptive-reference-20261113/darktable-native-mapping-20261207/comparison.png)

| 软件与输出 | 青光参考的脸颊冷向变化 | 加暖后的脸颊暖向变化 | 青光参考的左右浅背景冷向变化 |
| --- | ---: | ---: | ---: |
| darktable 5.6.2 默认 PNG | 55.99 | 20.29 | 5.44／4.51 |
| 剪映 11.9.3 的 80 档原生预览 | 13.40 | 10.47 | 5.40／4.81 |
| 映色课程版 `ef94536` 的 100% MP4 同帧 | 35.21 | 10.26 | 9.93／5.07 |

单位为 8 位 RGB 码值。冷向变化是相对于各软件关闭调色结果的 R−B 下降量。暖向变化是同一青光参考叠加暖调后输出的 R−B 上升量。darktable 的暖向响应比剪映预览高 9.82，落在目标范围之外，两者默认使用的参数和风格强度不同，表中数值只对应已测档位。四处测区都未出现新的高光剪切。把参考加暖后，darktable 白色背景两个测区的亮度下降 4.60、8.04。默认的全图调色让浅背景与脸颊产生不同的变化，暖向测量不能代替明暗和完整风格评价。

原生窗口读数为 3 个簇、色彩主导 100%、直方图均衡 50%，均为该新配置实例的默认值。拿到青光、暖调两份 XMP 后关闭隔离暗房。关闭调色的 sRGB PNG 与输入逐像素一致。默认 PNG 暖调和脸颊冷向均未通过预设开发线，两处浅色背景和剪切通过。结束直接接入这套默认全图映射的配置。三款软件的具体输出路径如表所示，剪映调色成片仍受会员导出限制。这个案例已在开发中多次使用，结果仅用于观察原生取色及保护区域的差异。 [沿用的剪映取样与限制](2026-12-07-jianying-portrait-strength.md)

## 复现

在隔离暗房按文件名顺序导入 `01-cyan-reference.png`、`02-cyan-target.png`、`03-warm-reference.png`、`04-warm-target.png`。两张目标是同一第 1 秒 PNG 的副本。参考先按 acquire as source，切到对应目标后按 acquire as target。离开暗房后使用实际 XMP CLI 重放。第一次在长中文路径下的某次导出写出 PNG 后进程返回非零，保留该日志。改在短 ASCII 临时路径，重新用相同文件及设置导出，六次退出码均为 0。开启时日志确有原生 colormapping 节点，旁路只关闭该节点。前后顺序交换时三个状态的 RGB 像素一致。对最终脚本再次重跑得到同一数值与像素哈希，并从实际落盘结果独立复算了八项红蓝差。随机的颜色簇采集只做一轮，复现限定于固定的原生 XMP。回执 SHA-256 为 `a014cd24a8f9d7a44bc44f1f087bbde7cbcb305ce65b9b4f64ddc5314668e7ce`。 [版本、逐项数值与文件身份](2026-12-07-darktable-color-mapping-evidence.json)

~~~powershell
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$base = 'outputs/adaptive-reference-20261113/darktable-native-mapping-20261207'
$probe = 'experimental/adaptive-reference-20261113/probe_darktable_color_mapping.py'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $probe "$base/media" 'E:/darktable/bin/darktable-cli.exe' "$base/replay-new"
~~~

用最新版映色课程候选 `ef945360b13f17ba465cf646a68210cfd7c93844` 重出两份参考的 0% 与 100% 成片。以固定第 1 秒分析和默认手动参数，经实际上传、分析及导出。四份 MP4 与对应的四份 PNG 均与上一课程候选的剪映对照记录逐字节一致。 [课程版复跑回执](../../outputs/adaptive-reference-20261113/darktable-native-mapping-20261207/current-yingse/evidence.json)
