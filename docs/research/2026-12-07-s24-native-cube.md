# 用课程版现有入口导出 S24 偏好白平衡

已知参考中性版与偏好版时，线性 RGB 拟合能在开发对照重放有意暖调，并可生成固定 sRGB CUBE。本轮先核对现有软件是否已经能完成这一件事。参考中性版作为同画面目标，偏好版作为参考。经实际课程版 PNG 和 CUBE 导出，让另一场景通过外部读表应用同一份显影。 [配对实验和精确色表](2026-12-07-s24-preference-wb.md)

固定原实验的三个同源前后对、独立的目标真人与室内样片、课程候选 `ef94536`、80% 强度及默认手动参数。通过原有分析接口记录同画面认证，经实际导出请求下载 PNG 和支持的 sRGB CUBE。用既有 FFmpeg 浮点流程把色表读到两个与参考不同的目标上，按原配对比较可用的五个组合。对照采用上一阶段的离线固定白平衡效果和同源前后强度合成。分别记录文件读回、已知效果的表达误差和认证输出。跨场景空间映射应拒绝普通固定 CUBE。

沿用剪辑交接的 MAE ≤0.5 RGB8、P99 ≤1、最大通道差 ≤4 判据评估能否交付这一份精确效果。若现有软件稳定达到要求，保留软件入口和完整回执。若无法达到，优先检查现有同画面认证、固定映射表达和导出精度各自占多少。单遍预计 2 分钟，无训练或新增依赖。只验证这批已用开发照片及固定白平衡变换，正式独立人像、视频及单参考自动调色的目标仍按原口径验证。


## 旧版实际行为

三个参考都来自各自同一张 RAW 的中性和偏好显影。课程版能为 0004、0027 导出 CUBE。影响更强的夜景 0007 被颜色样本病态条件拦下，实际走空间路径，在同画面 PNG 上的平均误差为 7.88 RGB8，无法从现有界面导出固定色表。把 0007 的参考与另一张照片直接混搭时，跨场景空间路径也正确拒绝固定 CUBE。 [旧版实际验证](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/native-cube/results.json)

## 独立候选

原因是旧仿射使用 sRGB 码值和常数项，输入色彩变化窄时难以稳定区分各项。候选只在原结构过线、旧颜色拟合因条件数拒绝且同尺寸无透明区域的情况下尝试线性 RGB 3 × 3 模型。固定颜色范围、空间留出、局部误差和细纹理核对，输出沿用旧的预览与固定色表导出。仿射拟合原本接受的结果优先使用旧路径。真实重新拍摄的旧反例全部保持原判断，其中 3 个原版已接受、44 个原版已拒绝。14 个已知前后例的原判定也一致。本轮的新增支持来自特定可表达的低色彩变化输入，并保留对重拍误判的限制。 [47 个反例和 14 个正例逐条结果](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/candidate-controls.json)

| 0007 夜景暖调 | 结果 |
| --- | --- |
| 候选同画面认证 | 留出平均误差 0.339 RGB8，细纹理相关 0.983 |
| 软件 PNG 的同画面误差 | 7.88 → 0.19 RGB8，P99 从 16 降到 1 |
| 软件导出的 CUBE 回读到真人 | 平均 0.023 RGB8，最大通道差 1 |
| 同一 CUBE 回读到室内变化 | 平均 0.009 RGB8，最大通道差 1 |
| 同一 CUBE 用于整段有声视频 | 75／75 帧通过，最差平均误差 0.052 RGB8，最大通道差 4。25 fps 时间戳与 PCM 音频保持。FFmpeg 从解码到查表、渲染、编码用 0.89 秒。 |

同画面 PNG 的最大误差仍为 22 RGB8。1,561 个超出 4 RGB8 的通道都来自原图或参考已接近黑白端点的像素。在原图恰为 [255，255，255] 的区域，参考的蓝通道从 224 到 255。80% 合成后这些完全相同的输入要求的蓝通道从约 230 到 255，任何普通固定色表的最大误差至少为 12.5。这解释了同画面 PNG 仍有个别高光不过线，以及同一个 CUBE 能在其他可表达素材上精确交接的原因。 [夜景旧版 PNG](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/native-cube/img_0007-native.png) · [候选 PNG](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/linear-candidate-video/img_0007-native.png) · [有声实验成片](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/linear-candidate-video/native-cube-video.mkv)

此能力供有同一照片调色前后图的人使用。普通跨场景单参考的肤色和浅色偏差，仍按既有独立标准验收。现有试验仅用全部已消费的素材。


## 交付和复现

候选提交为 `ac6469f0d8b686759817fdfadee4974fb98077ac`。分支与远端核对一致。基础 92 项及研究 408 项测试通过。初次回归在隔离工作树缺少既有的剪映成片回执和 ICTone 暂存文件，连接既有素材并令 ICTone 测试读取原研究目录后重新执行。浏览器按正常导出入口复跑 7 份旧媒体，PNG、MP4、ProRes MOV 和四份固定 CUBE 与上一课程候选逐字节一致。预览、微调、撤销重做、工程恢复及跨场景隐藏 CUBE 均通过。候选提交后重新用另外一种样片顺序出片，固定色表和实测数值一致。FFmpeg 查表转码的两次完整耗时为 0.89 和 0.86 秒，课程版分析和文件下载不计入该计时。

本机操作时，导入同一夜景原片的中性与偏好 PNG，默认微调，强度设为 80%。分析后从「同画面调色」导出 sRGB CUBE。 [启动独立候选](<C:/Users/HP/.codex/worktrees/course-linear-aligned-fallback/创新联合大作业/00-从这里开始/15-打开映色课程版.cmd>) · [中性版](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/forward/reference-img_0007-neutral.png) · [偏好版](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/forward/reference-img_0007-preference.png) · [回退说明](https://github.com/GoalActionYes/YingSe/blob/ac6469f0d8b686759817fdfadee4974fb98077ac/docs/COURSE_ALIGNED_LINEAR_FALLBACK.md)

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$runtime = 'C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1205-1369-0_26.1205.1369.0_x64__3k8sg7r9htsxt/dependencies/python/Lib/site-packages'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages;$runtime"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-aligned-fallback/创新联合大作业'
$work = "$b/s24-wb-preference-20261207"
$video = "$b/course-rec709-nle-import-final-a/input-audio.mp4"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/probe_s24_native_cube.py" "$work/forward" $course "$work/native-cube-replay" --revision ac6469f0d8b686759817fdfadee4974fb98077ac --reverse --video $video
~~~

[旧版和候选数值回执](2026-12-07-s24-native-cube-evidence.json) · [软件导出的本机 CUBE](../../outputs/adaptive-reference-20261113/s24-wb-preference-20261207/linear-candidate-verified/img_0007-native.cube)
