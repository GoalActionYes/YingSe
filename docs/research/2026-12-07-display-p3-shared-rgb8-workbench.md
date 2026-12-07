# 统一取整能让两种 10 位编码得到相同的映色成片

同一画面分别用 10 位 sRGB 和 Display P3 编码，统一 RGB8 取整后，两组人像经正常上传、分析和导出，预览和成片均匹配。关闭调色、青光参考、加暖参考的 MP4 及剪辑 MOV 逐字节相同。该配置改写了 26 份既有 10 位 sRGB 输出，未达到旧成片兼容门槛，保留为独立实验。 [成片对照](../../outputs/adaptive-reference-20261113/display-p3-shared-rgb8-20261207-125839-a/comparison.png) · [事前协议](../../experimental/adaptive-reference-20261113/display-p3-shared-rgb8-product-protocol.md)

## 正常软件入口的实际结果

固定工作台 `afd2a3f`、8 个已有视频、同一张青光参考及其加暖版。只在独立进程里把明确标记为全电平 GBR、使用 sRGB 传递曲线且原色为 BT.709 或 Display P3 的 10 位输入交给同一路径直接降为 RGB8。其余输入用既有规则。两轮均从空工作台数据目录运行，上传、分析、预览和 MP4、MOV 导出均走现有服务接口。强度取 0% 和 100%，其他手动参数保持默认。 [先前双边量化与单边失败](2026-12-07-display-p3-video-quantization.md) · [有损压缩的放大效应](2026-12-07-display-p3-bypass-encoding.md)

| 来源 | 两种编码间最大整图差 | 两种编码间最大脸颊差 | 音频与帧时间 |
| --- | ---: | ---: | --- |
| 第一组 10 位 FFV1 | 0.000 | 0.000 | 一致 |
| Gros 10 位 FFV1 | 0.000 | 0.000 | 一致 |
| 第一组 8 位 H.264 | 1.551 | 2.382 | 一致 |
| Gros 8 位 H.264 | 1.616 | 2.307 | 一致 |

表内单位为 RGB8，分别取每个来源的两种等色编码在四种导出中所有帧的最大整图均差和最大单颊均差。两组 10 位 FFV1 解码帧还与制作输入的 RGB8 原图一致。全部 32 份成片的帧数、帧时间戳与解码音频保持原状。画质数值和换参考的暖向增量差均通过本组既定门槛。 [数值与兼容回执](2026-12-07-display-p3-shared-rgb8-workbench-evidence.json)

## 对旧项目的影响

26 份 8 位 sRGB 文件逐字节保持，26 份 10 位 sRGB 文件均变化。第一组 10 位 sRGB 原色解码相对旧版平均改变 0.539 RGB8，关闭调色后的 MP4 整图差扩大为 1.081，双颊最大差为 1.550。上轮只改一侧编码质量没有解决两边一致的问题，本轮确认同一路取整能在两组固定素材的正常入口中处理这类差异。由于旧 sRGB 输出被改写，按已有兼容门槛不替换课程版。真实运动与跨场景风格是否更准确，还需各自的独立评估。

## 复现

从连续研究工作树使用已有素材、FFmpeg、Python 环境与模型。程序在进程内替换色彩转换钩子，结束后恢复，两个工作树的产品文件均未编辑。结果目录必须是新目录。

正常软件出片正序用时 97.69 秒，反序用时 98.42 秒，随后另行校验全部输出帧和音轨。105 个媒体文件和两份结果回执逐字节复现。独立检查也确认，除了 26 个 sRGB 8 位文件，26 个 Display P3 8 位文件同样与实验旧版一致。验证 34 种元数据组合，确认只有本轮声明的 10 位范围触发同一路径。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$course = 'C:/Users/HP/.codex/worktrees/course-display-p3-video/创新联合大作业'
$env:PYTHONPATH = ".;$r"
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$r/probe_shared_rgb8_workbench.py" $course $b "$b/display-p3-shared-rgb8-repro-$stamp-a"
& $py -X utf8 "$r/probe_shared_rgb8_workbench.py" $course $b "$b/display-p3-shared-rgb8-repro-$stamp-b" --reverse
~~~
