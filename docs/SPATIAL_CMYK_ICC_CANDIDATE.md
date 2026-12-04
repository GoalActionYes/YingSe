# 13 号 CMYK 图片输入修复候选

这个候选可以打开带有效 CMYK 色彩配置的 JPEG。它将配置应用到原始四个通道，得到 sRGB 后再执行原 13 号调色。此前版本会先把 CMYK 转为 RGB，留下无法应用的原配置。实测两张 JPEG 能上传，取帧、作为目标或参考分析以及等色同图检查随后均返回 HTTP 400。较早的 [ICC 修复](https://github.com/GoalActionYes/YingSe/commit/a2879fb2440b40a6eb62e11f4675e158a5a7c794) 已验证原四通道转换，本次接入继承透明边修复的独立 13 号候选。 [事前协议](../experimental/adaptive-reference-20261113/spatial-cmyk-icc-protocol.md)

## 启动与回退

在本机候选目录双击「00-从这里开始」中的「13-打开自适应调色新版.cmd」。本机工作树复用已有 13 号 Python 环境、FFmpeg 和冻结模型。用原 13 号或透明边候选里的同名文件回退。每个工作树的项目目录独立。沿用现有强度与手动调色顺序，PNG 和 MP4 保存实际空间效果，普通 CUBE 只能表达全局映射。

本版本通过色彩转换和透明边处理两类输入回归。普通图像的跨场景肤色与中性色仍需专门的画质验收。此次未换权重。带 CMYK 配置与不带配置的文件按各自已有解码语义输入；未标记 CMYK 继续采用原有回退方式。

## 验证结果

两张已用开发照片分别制作或复用带有效 CMYK 色彩配置的 JPEG。其中一张有 EXIF 旋转。将每张照片用 LittleCMS 独立解码出正确的等色 sRGB 版本，再通过正常 HTTP 上传、取帧、分析、预览及下载比较。图片出片使用 80% 强度以及色温、亮度微调。相同颜色的两种文件表示也通过同图恒等检查。

| 检查 | 已核对的结果 |
| --- | --- |
| CMYK 作目标和参考 | 两张图的取帧、预览和 PNG 成片分别与对应 sRGB 逐像素相同，八个旧版错误不再出现。 |
| CMYK 作视频参考 | 与等色 sRGB 参考导出的两份 MP4 文件哈希一致，完整解码 90 帧和音轨均一致。 |
| 透明边原行为 | 两组真实素材的 6 张 PNG 和 3 份 MP4 与此前透明边候选逐文件一致，含预览和解码复核。 |
| 运行和回归 | 正常启动器启动、查状态和复用同一服务，首页 HTTP 200。27 项空间调色相关测试、90 项共用 Python 回归、18 项前端回归通过，包含工程恢复、视频和撤销重做。 |

充当两种角色时，去掉有效配置后相对正确成片的差值为 7.17 至 20.60 RGB8。这个范围衡量错误文件颜色解释对出片的影响。真实测试的两次完整运行共核对 22 个源文件、成片及摘要的字节。独立目录首次执行旧全量测试时缺少历史验证样片与旧包内 FFmpeg。接入原本机资源后完整复跑，最终 90 项通过。 [结果与哈希](research/2026-12-04-spatial-cmyk-icc-evidence.json)

## 复现

使用固定身份的本机历史 CMYK JPEG 和透明边用有声短片，及先前的真实开发图。脚本复用正常工作台及已有透明边视频解码验证。文件指纹见数值摘要，实际照片、运行环境和出片留本机。候选所在工作树按 [透明边候选环境](REFERENCE_ALPHA_CANDIDATE.md#运行与回退)配置 13 号的本机依赖。输出使用新目录。

~~~powershell
$base = 'E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113'
$archive = 'C:/Users/HP/.codex/worktrees/image-icc-candidate/创新联合大作业/outputs/image-cmyk-red-v3/tagged.jpg'
$video = "$base/reference-alpha-video-with-tone.mp4"
$driver = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py "$driver/verify_spatial_cmyk_icc.py" $base $archive $video "$base/spatial-cmyk-recheck"
& $py "$driver/verify_reference_alpha.py" $base $video "$base/spatial-cmyk-alpha-recheck"
~~~
