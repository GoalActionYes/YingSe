# 旧 13 号平滑复核：默认 FFmpeg 切镜检测未能补足旧规则

在两种有意剪辑和五条无硬切视频上，FFmpeg 7.1 的 `scdet` 默认配置与旧 13 号给出相同的切点事件。它能找出室内接街景，但漏掉同一片段从第 30 帧回跳到开头，也把受控遮挡和整画面短时变亮的进入、解除判作切点。它没有新增命中，也未通过无误检门槛，结束直接接入默认配置的路线。 [事前协议](../../experimental/adaptive-reference-20261113/default-ffmpeg-cut-protocol.md) · [FFmpeg 官方参数](https://ffmpeg.org/ffmpeg-filters.html#scdet)

| 样例 | 已知要找的帧 | 旧 13 号、FFmpeg 默认 |
| --- | --- | --- |
| 同一人物视频回跳开头 | 30 | 两者均漏检 |
| 室内实拍接街景 | 104 | 两者均命中 104 |
| 连续人物运动 | 无 | 两者均无事件 |
| 受控左侧遮挡 | 无 | 两者均在 24、36 报切点 |
| 受控整图短时变亮 | 无 | 两者均在 24、36 报切点 |
| 真实人物相互遮挡 | 无 | 两者均无事件 |
| 真实街景行人横穿 | 无 | 两者均无事件 |

两种判定读取统一解码为 640 × 360、30 fps 的同一批 RGB 帧。FFmpeg 显式转换到 YUV444 后检查，使用默认阈值 10。旧规则直接调用 `TemporalGrid(relative_cut=True)`，记录实际的切点事件。首帧初始化不计切点。FFmpeg 在回跳边界的分数为 0.836，在室内接街景为 31.018，受控遮挡和亮度改变的误报分数为 14.491–16.498。两种规则各自的判定信号和数值尺度不同。 [逐帧索引、触发分值和素材哈希](2026-12-04-ffmpeg-default-cut-evidence.json)

## 更正旧合成对照的素材身份

用原尺寸 RGB24 的逐帧哈希核对 120 帧剪辑。前 30 帧和干净人物视频的头 30 帧完全相同，第 30 帧起和干净人物视频的全部 90 帧完全相同。此前“课程画面接人物片”的称呼来自文件用途，实际画面是同一机位、同一段人物运动重新开始。旧报告的 0.104–0.256 RGB8 编码前残留仍成立，应按同一素材回跳解释。它不能支撑原有规则漏掉真实异镜头的结论。影片中的真实异镜头、回跳、闪光及遮挡应单独登记。 [旧出片及其边界数据](2026-11-20-spatial-video-history.md)

## 复核

按正序和反序跑完七条输入，结果文件逐字节相同，SHA-256 为 `71fe507439d51c16db503c0edddc8a26c543bb5f1dccb4814a9bd533bc53d4b7`。原尺寸同源帧哈希另用 FFmpeg 直接复算一致。本轮只检验切点，未修改软件平滑、手动微调和 MP4 播放，也没有新一轮完整画质验收。演示工作台的既有独立版本仍可打开。 [旧 13 号视频实调和播放版本](https://github.com/GoalActionYes/YingSe/blob/44fca3586e275de74d1f804ab282dd26adc488e0/docs/OLD13_VIDEO_REVIEW.md)

在主项目已有研究环境下运行，输出指定为新的路径。各素材沿用协议与脚本内的固定清单，原片和完整视频保留本机。

```powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages"
& ./.tools/adaptive-env/Scripts/python.exe "$research/probe_default_ffmpeg_cut.py" $base "$base/old13-ffmpeg-default-cut-repro.json" --reverse
```
