# 同画面暖色参考对照：剪映原生与映色课程版

在这一组同画面的暖色参考视频中，映色在 50% 和 100% 两档均更接近参考。可见差别集中在灰阶和高光。剪映 100% 的高光更偏黄，暗部更偏红。映色 100% 保留了参考中的暖色梯度和高光关系。 [同素材并排图](../../outputs/adaptive-reference-20261113/jianying-course-paired-20261207-c/paired-comparison.png)

| 实际导出 | 50% 相对参考的平均误差 | 100% 相对参考的平均误差 | 100% 相对参考的均方根误差 |
| --- | ---: | ---: | ---: |
| 剪映专业版 11.6.0.14552 | 10.53 | 10.53 | 12.72 |
| 映色课程版 1f21f34 | 6.48 | 1.62 | 2.53 |

数值按 1 秒静止帧逐像素计，单位为 8 位 RGB 码值。两款软件各自的 0% 导出相对原片的平均差合计为 2.04。50% 这档，两款输出与参考的误差差为 4.05。100% 这档差为 8.91。两档都超过事前约定的可区分线。两款软件的滑杆定义可能不同，因此以满强度为主。 [事前协议](../../experimental/adaptive-reference-20261113/jianying-course-paired-protocol.md) · [数值与哈希](2026-12-07-jianying-course-paired-evidence.json)

## 来源与适用范围

剪映三份视频是用户此前在色彩克隆中实际导出的未调色、50% 和 100% 结果。原工程缓存的参考缩图与规定的暖色参考经缩放后平均差约 0.137 RGB8。剪映的原始项目设置未完整保留，分析位置约为第 1 秒。映色用同一原片和暖色 PNG，从实际分析与 MP4 导出接口重跑，固定第 1 秒，未添加手调，走通过结构校验的同画面映射。双方导出均为 SDR 960 × 540、30 fps，码率与其他容器标记不完全相同。 [原生文件与设置记录](../reference-color-acceptance.md) · [映色版本与算法范围](https://github.com/GoalActionYes/YingSe/blob/1f21f3480ccc16ced4034b46f9dae7e1f23ff76d/docs/OLD13_COURSE_CUBE_HANDOFF.md)

100% 的静止首尾平均差为剪映 0.47、映色 0.54，原片两端自身为 0.29。受采样和编码影响，该抽查不支持判定全片时序优劣。这个色块样片能检查同画面还原与高光色偏，不能衡量跨场景人像、白墙保护或新版本剪映的表现。

下一次实测应优先取同一组真人原片及带有明确冷暖风格的异景参考，固定两款软件的原色和满强度输出，分别判断肤色、浅色物和背景的风格变化。该轮的素材与真实评价单独记录。若要保留同画面固定风格，可用课程版 CUBE。空间调色需用成片交接。 [外部调色重放](2026-12-07-darktable-course-cube.md)

## 复现

复现使用隔离的映色课程版数据目录和既有 FFmpeg，核对五份历史输入的哈希。正反序的 26 个媒体和对照文件逐字节一致，另用 Pillow 从实际落盘帧独立复算四项参考误差。原生视频、参考图、映色导出和对照图保留本机。最初复用另一项研究的 HTTP 请求代码时触发了额外图像依赖，改用标准库请求相同的产品接口，原产品代码未修改。

~~~powershell
$course = 'C:/Users/HP/.codex/worktrees/course-cube-handoff/创新联合大作业'
$driver = 'experimental/adaptive-reference-20261113/probe_jianying_course_paired.py'
$out = 'outputs/adaptive-reference-20261113'
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $driver $course 'outputs/剪映人工验证' "$out/jianying-course-paired-repro" --reverse
~~~
