# 剪辑用 ProRes MOV 候选

这版在 13 号课程候选的导出菜单增加「MOV · ProRes 422 HQ」。导入视频与参考、完成分析后选择该格式。人物、背景、手动微调和已有时序处理先按照映色的现有路径渲染，再写入剪辑中间文件。CUBE 继续适用于通过校验的同画面固定调色。 [CUBE 导出](OLD13_COURSE_CUBE_HANDOFF.md) · [离线编码选择依据](https://github.com/GoalActionYes/YingSe/blob/a537c854940782f016fef2acbe60d5b4137c9aea/docs/research/2026-12-06-nle-grade-handoff.md)

从候选工作树双击 [15-打开映色课程版.cmd](../00-从这里开始/15-打开映色课程版.cmd)。支持源视频时间戳从零起始、可精确确认恒定帧率、方形像素及偶数画面尺寸的 SDR 视频。按显示时间校验源视频包，发布前再检查输出的帧数、帧率、尺寸、格式和音轨。MOV 使用 10 位 4:2:2 ProRes 422 HQ 和首条 PCM 音轨。软件当前在 8 位工作画面中调色。切镜标记仍按时间指定，导出时对应到该时刻及之后的第一帧。变帧率等未通过时间戳检查的素材可继续选择原有 MP4 入口。

## 验证的范围

两次从浏览器导出同一段不同场景参考的调色视频。两份文件逐字节一致。源片和 MOV 都有 75 帧、25 fps、640 × 360 和 133,120 个 44.1 kHz 单声道样本。PCM 回读的最大差为 1 个 16 位码值。1.2 秒切镜在第 30 帧重置了平滑，格式与切点在工程重载后保留。

复解码与同轨迹编码前空间调色比较，最差整图帧的平均误差为 0.935 RGB8，暗部为 0.766。74 个有足够低变化像素的相邻帧中，新增误差最高为 0.469 RGB8。文件约 13.38 MB。两次从点击导出到下载链接出现为 3.41 和 3.91 秒，范围含排队、时间戳校验、解码、推理、渲染、PCM 和视频编码以及结果探测。分析已经完成，点击前分析及下载用时另计。这个样例没有测复杂运动、遮挡的独立画质。

PNG、MP4 和图片及视频的 CUBE 在这两次浏览器测试中分别与上个 CUBE 候选逐字节一致。另验证真实变帧率输入在 MOV 发布前被拒绝，以及一段无音轨、24000／1001 fps 的测试视频能保留源帧率和 12 帧。23 项空间及导出测试和 92 项常规回归通过。首次浏览器试验因切换素材时预期的 MP4 播放请求取消被测试器误判，修正测试后两遍复跑。 [复验摘要与文件哈希](research/2026-12-06-course-editing-mov-evidence.json)

保留浏览器的 MP4 成片回看。MOV 可下载后交给剪辑软件。时间戳检查不延伸到原容器时码、其它音轨、HDR 或可变帧率。Premiere 和达芬奇的实际导入以及与其原生匹配的同素材比较仍需实测。跨场景自动调色的完整画质目标继续按原标准验收。

## 复跑与回退

候选以 `02490f7` 的 CUBE 交接工作树为基线。需要回退时打开该提交的独立副本或上一课程候选的 15 号入口。完整版 MOV 和录制素材保留在本机。使用既有 Python、FFmpeg、Edge、Playwright Core 和固定权重。

~~~powershell
$b = 'E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages"
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/verify_browser_workbench.py" --run course-editing-mov-repro --fixtures "$b/spatial-workbench/certified-browser-fixtures-v1" --browser-executable 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe' --playwright-module "$b/negs-same-exposure-source/playwright-runtime/package/index.js" --monochrome-reference --require-editing-mov
~~~

[实现计划](superpowers/plans/2026-12-06-course-editing-mov.md)
