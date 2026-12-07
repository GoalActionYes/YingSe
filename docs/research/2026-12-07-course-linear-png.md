# 线性 PNG 课程候选的复现与验证

同一参考的线性 PNG 与标准 sRGB 两种编码，在旧课程版导出的人像和白球服成片上平均相差 23.38 和 20.03 RGB8。独立候选 `ef945360b13f17ba465cf646a68210cfd7c93844` 两组均降至 0。 [线性导入前后实图](../../outputs/adaptive-reference-20261113/course-png-linear-20261207/comparison.png) · [候选范围和回退](https://github.com/GoalActionYes/YingSe/blob/ef945360b13f17ba465cf646a68210cfd7c93844/docs/COURSE_LINEAR_PNG.md)

## 决策与实验

先在旧课程版 `358c0f9` 重现导入问题。线性 PNG 的 `gAMA=1` 获得的应用工作像素等于原始样本，旧版把它当成已经由 sRGB 编码的 RGB8 再交给同一调色算法。改进只识别线性声明和可判断的 sRGB 原色。无原色声明沿用产品假设。其他原色、其他伽马值和现有的 ICC、cICP、sRGB 路径保持原有处理范围。对参考和目标均在分析之前转换，透明度和认证规则仍由既有解码路径处理。未换权重和训练数据。 [PNG 规范](https://www.w3.org/TR/png-3/#gAMA-chunk)

按同一批线性 RGB8 样本生成两种编码，用同一目标、参考、80% 强度和默认微调出片。用 0% 导出确认目标解码。加入 W3C 测试库的 `g10n2c08.png`，该文件仅有线性伽马声明。其导入工作像素相对规范计算的误差从 16.21 降到 0 RGB8。照片、预览和目标解码均要求逐像素一致。再要求有声 MP4 完整 90 帧的解码 RGB 和 PCM、同画面固定 CUBE 对两种编码一致。保留两份历史开发素材用于工程验证。 [W3C 源样片目录](https://dev.w3.org/SVG/profiles/1.1F2/test/images/PngSuite/)

候选正、反序的报告和输出哈希一致。提交后用同一软件入口重跑，确认版本和像素结果。基础测试 92 项、空间与导出测试 37 项通过。浏览器原有流程验证通过，七份旧样例下载逐字节相同，涵盖 PNG、MP4、ProRes MOV 和四种固定 CUBE。涉及活动镜头和不同输出编码的既有退化门槛沿用原先协议。本轮的两组新对照验证编码等价，普通跨景肤色与白墙的画质仍按原验收要求执行。 [浏览器复跑结果](<C:/Users/HP/.codex/worktrees/course-linear-png/创新联合大作业/outputs/adaptive-reference-20261113/spatial-workbench/course-linear-png-browser-20261207/results.json>)

## 复现

从研究工作树运行。两张已用过的开发样片、视频及透明引用由本机历史实验提供，媒体和权重仍留本机。官方 PNG 样片置于 `outputs/adaptive-reference-20261113/course-png-linear-20261207/g10n2c08.png`，SHA-256 为 `0448508b52ae28f5dc321ff29484883c265810d458e21ad04cd1d2283ad6568f`。候选提交的回执 SHA-256 为 `eb11372f38ad973ca973385b7bd41b85e00079a660525646760008ac28b77b9b`。 [旧版基线](../../outputs/adaptive-reference-20261113/course-png-linear-20261207/base/evidence.json) · [候选提交回执](../../outputs/adaptive-reference-20261113/course-png-linear-20261207/verified/evidence.json)

~~~powershell
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$env:NO_PROXY = '127.0.0.1,localhost'
$b = 'outputs/adaptive-reference-20261113'
$old = 'C:/Users/HP/.codex/worktrees/course-webp-alpha/创新联合大作业'
$course = 'C:/Users/HP/.codex/worktrees/course-linear-png/创新联合大作业'
$probe = 'experimental/adaptive-reference-20261113/probe_course_linear_png.py'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 $probe $b $old "$b/course-png-linear-20261207/replay-before" --baseline
& $py -X utf8 $probe $b $course "$b/course-png-linear-20261207/replay-fixed" --reverse
~~~
