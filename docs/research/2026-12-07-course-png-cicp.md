# PNG 色彩声明等价时的跨场景成片修复

旧课程版忽略 PNG 的 cICP。保持两张实景参考的 RGB 数值不变，只把 Display P3 声明从 ICC 换成 cICP，真人和白球服的整帧成片差分别为 0.30 和 0.60 RGB8，真人两侧脸颊为 1.67 和 1.80 RGB8。课程候选在解码时识别全范围 RGB 的 Display P3 和 sRGB 声明。复跑后，两种 Display P3 标签的整帧、脸颊和两份以该图作目标的 PNG 均逐像素一致。 [事前协议](../../experimental/adaptive-reference-20261113/course-png-cicp-protocol.md) · [PNG 第三版规范](https://www.w3.org/TR/png-3/#cICP-chunk)

| 对照或回归 | 验证结果 |
| --- | --- |
| 同像素的 P3 ICC 与 P3 cICP | 两组 PNG 的平均差均从非零降为 0。 |
| P3 cICP 和 sRGB ICC 同存 | 两组跟随 P3 声明，与 P3 ICC 控制的成片逐字节一致。 |
| 原有 ICC、无标签、显式 sRGB | 与旧版的相同输入逐像素一致。 |
| 两种 P3 声明用于有声视频和同画面色表 | 两份 MP4、90 帧的完整解码、PCM 音频和两份实际 CUBE 均一致。 |
| 回归 | 92 项基础测试、31 项空间测试通过。浏览器的七份下载和透明参考回归的 21 份文件哈希与此前版本一致。启动器实际启动与停止通过。 |

先在旧版看到四个断言失败，再复跑修复。首轮基础套件发现隔离工作树缺少本机已有测试素材，补接相应目录后全套通过。候选的两种运行顺序回执逐字节一致。两张实景参考都来自已用开发素材。设计只处理两种已验证的 SDR 声明，保留旧的其他格式与色彩配置读取途径。它消除了一类在分析前引入的偏色。普通双图跨场景画质和完整正式验收仍待完成。 [数值、哈希和版本](2026-12-07-course-png-cicp-evidence.json) · [候选启动、效果和回退](https://github.com/GoalActionYes/YingSe/blob/fc8e9a195b1cd2b074721b7b290720b8cf6b6483/docs/COURSE_PNG_CICP.md)

## 复跑

研究工作树使用已有 Python、两组开发图和 ICC 配置。下列命令使用已经提交的本机软件候选，重新走应用上传、分析和导出接口。旧工作树可用同一命令复测照片，省略 `--extra-exports`。原件、完整图和视频留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$course = 'C:/Users/HP/.codex/worktrees/course-png-cicp/创新联合大作业'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 'experimental/adaptive-reference-20261113/probe_course_png_cicp.py' $b $course "$b/course-png-cicp-repro" --extra-exports --reverse
~~~
