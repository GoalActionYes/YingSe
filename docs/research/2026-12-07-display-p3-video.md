# 同一画面换成 Display P3 视频后为什么变色

相同真人画面用两种明确声明的色域编码后，旧映色会读出不同肤色。在解码进工作色域时换算原色，能够减轻这类额外偏差。两组有调色的无损输入达到了预定肤色门槛。第一组在关闭调色后仍有一处超过旁路门槛，本轮实验保留在独立分支。 [事前协议](../../experimental/adaptive-reference-20261113/display-p3-video-protocol.md)

## 对照方法

取两组已经用于剪映开发对照的目标原色帧。分别将同一帧做成有音轨的 sRGB 与 Display P3 SDR 视频，每份均明确写入原色、传递函数和色彩矩阵。使用独立的 RGB 原色矩阵换算，把同一画面编码成两个色域。Display P3 和 sRGB 的传递曲线相同，原色不同。无损对照用 25 fps 的 10 位 RGB FFV1，另用相同帧率的 8 位 H.264 YUV 检查常见采样路径。两份已登记的异景青光和加暖参考保持不变，走相同的软件分析、预览及实际 MP4、MOV 导出接口。 [Display P3 定义](https://www.w3.org/TR/css-color-4/#predefined-display-p3) · [原剪映双人像对照](2026-12-07-current-course-vs-jianying.md)

最初的转换在 FFmpeg 降到 RGB8 后使用 ICC，无法达到两个无损目标的脸颊联合门槛。改为在降位之前通过 FFmpeg 处理。固定输出 16 位的中间转换还会增加一次精度变化，另以原来源位深进入 RGB8 解码，保持旧路径的精度边界。后者作为本轮实验保存。所有渲染只读当前输入和参考。原参考与标注不进入新规则。

## 实际输出

表值为两种等色编码的两颊中较高的平均绝对差，单位为 RGB8。第一组旁路左颊为 5.32 → 1.552，超出 1.50 门槛。关闭效果的帧在进入编码前，同位置的差值为 0.270。报告保留旁路失败。 [旧版本机成片图](../../outputs/adaptive-reference-20261113/display-p3-video-20261207-old-with-bypass/comparison.png) · [实验版本机成片图](../../outputs/adaptive-reference-20261113/display-p3-video-20261207-native-depth/comparison.png)

| 同画面的视频输入 | MP4 关闭调色 | MP4 青光参考 | MP4 加暖参考 | MOV 加暖参考 |
| --- | ---: | ---: | ---: | ---: |
| 第一组 10 位 RGB | 5.90 → 1.55 | 2.92 → 1.42 | 2.50 → 1.35 | 2.18 → 0.52 |
| Gros 10 位 RGB | 5.65 → 1.43 | 3.50 → 1.32 | 3.41 → 1.43 | 3.06 → 0.45 |
| 第一组 H.264 | 6.23 → 2.33 | 3.06 → 2.04 | 2.84 → 1.86 | 2.38 → 1.20 |
| Gros H.264 | 5.78 → 2.25 | 3.79 → 2.02 | 3.78 → 2.08 | 3.36 → 1.29 |

青光替换为加暖参考后，实验版暖向变化在两种编码间的最大差为 1.29 RGB8，低于 2 的开发线。52 份 sRGB PNG、MP4、MOV 逐字节保持。32 个有声短片与原版相比，解码音频和逐帧时间戳一致。两个受控目标均为重复静帧，没有涵盖运动、遮挡、混合色域或不同软件的导出解释。 [逐区数值、阈值和文件身份](2026-12-07-display-p3-video-evidence.json)

## 工程核验与后续

31 项试验和相关回归、5 项核心测试通过。Edge 中核对普通视频播放时调整强度、撤销重做、项目恢复、图片导出、固定 CUBE 与剪辑 MOV。普通 MP4 90 帧，剪辑 MOV 25 fps、75 帧且带音轨。首轮浏览器验证同时传入了两项模式开关，MOV 模式优先，脚本未生成播放预览；分开执行后通过。素材制备阶段也明确补入了帧级标签，并以 25 fps 的恒定帧时间及 PCM 音轨避免把错误输入当成产品色偏。

本轮确认并减轻了输入格式造成的额外偏色。原来的跨场景问题仍需要能区分参考现场照明与有意风格的开发素材。后续继续沿用已登记的固定相机、实拍换灯和编辑前后控制。正式独立素材保持封存。

## 本机复现

从冻结的本机输入按反序复跑用时 101.4 秒，包括应用分析、出片、抽帧和核对。正反两遍的 105 份 PNG、MP4 和 MOV 逐字节一致，报告回执一致。本机复验使用 ac6469f 及下方所列实验工作树。 [实验源码、启动和回退](https://github.com/GoalActionYes/YingSe/blob/afd2a3f2ca0c9cfbb4dbd39144943958e8673521/docs/COURSE_DISPLAY_P3_VIDEO_EXPERIMENT.md)

运行于研究工作树。原 PNG、生成视频和完整图板留本机。工作树继续使用已有 Python、权重及 FFmpeg。可使用 `prepare` 子命令将本机既有 PNG 编码为另一套受控输入。复查下列已归档结果时使用原来冻结的 `controls`，以便与首轮输入回执核对。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_display_p3_video.py'
$py = '.tools/adaptive-env/Scripts/python.exe'
$inputs = "$b/display-p3-video-20261207-controls"
$old = 'C:/Users/HP/.codex/worktrees/course-linear-aligned-fallback/创新联合大作业'
$new = 'C:/Users/HP/.codex/worktrees/course-display-p3-video/创新联合大作业'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
& $py -X utf8 $driver render $old $inputs "$b/display-p3-video-old-$stamp"
& $py -X utf8 $driver render $new $inputs "$b/display-p3-video-exp-$stamp" --reverse
& $py -X utf8 $driver evaluate "$b/display-p3-video-old-$stamp" "$b/display-p3-video-20261207-candidate" "$b/display-p3-video-exp-$stamp" "$b/display-p3-video-review-$stamp.json"
~~~
