# 已知 sRGB 色表在 BT.709 视频中的导出验证

同一份已验证的 sRGB CUBE，显式转换传递函数后降低了 BT.709 视频导出的暗部误差。两条路径的整图和暗部逐帧检查均通过，但硬切之后均有四个相邻帧超过时间稳定性门槛。显式转换未达到视频通过条件，保留为工程对照。 [事前协议](../../experimental/adaptive-reference-20261113/srgb-cube-video-transfer-protocol.md) · [照片端的查表验证](2026-12-04-darktable-author-wheel-cube.md)

## 实际成片

输入为 1920 × 1080、30 fps、190 帧、约 6.33 秒的无声测试片。前段是实拍室内人物遮挡，后段是实拍街景；第 103、104 帧之间安排已知硬切，帧号从零开始。固定使用一份已烘焙 80% 强度的 CUBE，沿用原有 JobManager 导出，另用显式转换到 sRGB、查表并转回 BT.709 的 FFmpeg 导出。两条路径均写出 H.264 CRF 18、有限范围 BT.709，完整保留 190 帧及 `1/30` 时间基。原始素材没有足够的传递函数标记，构建测试片时将解码 RGB 视为 sRGB，再编码为明确标记的 BT.709。 [现有路径和显式转换的对照](../../outputs/adaptive-reference-20261113/srgb-cube-video-transfer-20261204-c/compare.png) · [本机视频](../../outputs/adaptive-reference-20261113/srgb-cube-video-transfer-20261204-c/srgb-aware.mp4)

| 指标 | 现有 JobManager | 显式传递函数转换 |
| --- | ---: | ---: |
| 46 帧中最高整图平均绝对误差 | 2.677 | 2.459 |
| 46 帧中最高暗部平均绝对误差 | 2.680 | 2.359 |
| 切点前／后整图误差 | 1.662／2.108 | 1.653／1.780 |
| 切点前／后暗部误差 | 2.187／2.184 | 1.599／1.698 |
| 稳定像素的最大相邻帧残差变化 | 1.723 | 1.699 |
| 40 处可比较相邻帧中超线数量 | 4 | 4 |

误差以 8 位 RGB 码值计。参照是对同一输入解码到 sRGB 后，使用 CPU 查表得到的编码前结果。逐帧误差上限为 3。相邻帧只比较输入各通道变化至多 2 的像素，要求至少 1,000 个像素，额外残差变化上限为 1.5。两条路径均在街景开头帧号 105、106、108、109 超线。该结果尚无法确定波动分别来自 H.264 压缩、色度采样还是其他环节，也不能以数值超线推断所有观众一定能看到闪烁。 [失败帧、测区、哈希和计时](2026-12-04-srgb-cube-video-transfer-evidence.json)

## 耗时和适用范围

两遍的探测与已知色表校验分别用时 1.421 和 1.329 秒。JobManager 从导入已就绪的测试片到完成并核验 MP4 用时 4.907 和 4.734 秒，含本机文件导入。显式转换的 FFmpeg 流程从解码到编码完成用时 3.422 和 3.437 秒。两者的启动、文件操作和回执范围不同。

另把显式转换流程拆开串行运行。解码和输入色彩转换分别用时 0.844、0.844 秒，查表与中间文件读写 1.031、0.969 秒，输出转换和编码 2.235、2.266 秒。各段包含实际文件读写，端到端数据用同一条 FFmpeg 命令取得。所有计时均在测试片准备完成后记录，静态已知色表无模型分析或推理。另行逐帧核验和画质评分也未计入上述导出耗时。音频、HDR、可变帧率、普通参考的自动分析和完整产品视频验收仍待相应测试。

## 复核与复现

首次预检中的 `zscale` 直接请求打包 RGB 时拒绝 RGB 矩阵。为滤镜声明平面 RGB 中间格式后复跑，协议的采样窗口和门槛沿用原值。随后交换两条导出路径的执行顺序，输入、色表、两份完整 MP4、逐帧帧序校验、评分报告和对照图均逐字节一致。再次独立核对输出文件哈希及帧内与帧间门槛。模型、CUBE、素材及完整视频留本机。本轮未修改产品导出代码。

沿用本机已安装的 FFmpeg 7.1、研究环境与既有实拍片段。在项目根目录运行。Windows 导出临时路径过长时，可把项目映射到空闲短盘符，再从对应盘符运行。为每次实验使用一个新输出目录。

```powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
& ./.tools/adaptive-env/Scripts/python.exe "$research/probe_srgb_cube_video_transfer.py" $base "$base/srgb-cube-video-transfer-repro" --reverse
```
