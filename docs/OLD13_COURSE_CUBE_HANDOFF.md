# 同画面 CUBE 导出候选

本候选在 13 号课程界面增加同画面固定调色的 CUBE 导出。导入图片或视频及该画面的调色稿。视频定位到样帧对应时刻后，点击「应用此帧」。同画面校验通过时，导出格式出现「.cube · 同画面调色」。导出的 64³ 色表包含当前强度及基础、HSL、曲线微调。自动路径仍沿用 13 号。 [同画面校验的来历](research/2026-11-15-certified-aligned.md) · [原型对照](https://github.com/GoalActionYes/YingSe/blob/a537c854940782f016fef2acbe60d5b4137c9aea/docs/research/2026-12-06-nle-grade-handoff.md)

从本工作树双击 [15-打开映色课程版.cmd](../00-从这里开始/15-打开映色课程版.cmd)。首次需要已有本机 Python、FFmpeg 与第 13 号固定权重。项目保存在本工作树的独立本机目录。CUBE 在剪辑时间线上的位置应接收已准备的 SDR sRGB。另以 Rec.709、Log 或 HDR 工作的时间线需要匹配相应转换。剪辑应用中需要原色时，请直接使用原片。空间调色和纯黑白专用路径继续用图片或视频交付。关闭克隆且保留手动调整时，已验证的同画面路径仍可导出当前调整。

## 结果

| 读回路径 | 照片，50% 强度和亮度微调 | 短片选择的第 1 秒参考帧 |
| --- | ---: | ---: |
| FFmpeg 32 位浮点 RGB，最后按映色规则取整 | 平均 0.0004 RGB8，最大 1 | 平均 0.0012 RGB8，最大 1 |
| FFmpeg 直接 8 位 RGB | 平均 0.9927 RGB8，最大 1 | 平均 0.2699 RGB8，最大 1 |

两种插值各自得到表内读数。首次浏览器测试已完成下载，但照片的直接 8 位重放未达到原定平均误差 0.5 的要求。保持导出的 CUBE 不变，用 OpenColorIO 和直接输入归一化浮点 RGB 的 FFmpeg 复测，读数一致，方法能够区分查表计算与额外精度转换的误差。原 8 位反例留在复验记录。两遍新的浏览器运行均能从照片和选定视频帧导出，恢复照片 CUBE 的格式、强度和亮度，换成普通参考后隐藏 CUBE，并复测 0% 原色旁路、撤销和已有 PNG／有声 MP4。两遍的 CUBE 逐字节一致。以相同设置复测上一版，候选的 PNG 和有声 MP4 分别和基线逐字节一致。通过 21 项空间与导出测试和 92 项常规参考调色回归。启动器的启动、复用和停止检查通过。 [复验数据](research/2026-12-06-course-cube-handoff-evidence.json)

这是同画面功能的候选，适合进一步做真实剪辑导入。Premiere 和达芬奇读取、色彩管理和两款软件默认匹配的对照尚未实测。空间调色的跨场景画质继续按正式门槛验收。

## 回退与复验

回退时打开上一工作树已确认的课程版入口，基线提交为 `81fc153`。候选的两个 CUBE 和验证成片只存在于本机验证目录。已有项目可按原方式恢复。若把候选工程交给旧版继续编辑，选择旧版支持的 PNG 或 MP4 导出。

在候选工作树的项目根目录运行。两遍采用新输出目录，跑同一套照片、视频和现有功能检查。已有 Playwright Core、Edge 及测试素材路径按本机准备情况调整。

~~~powershell
$b = 'E:/Projects/创新联合大作业/outputs/adaptive-reference-20261113'
$r = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$r;.tools/tf-convert-env/Lib/site-packages"
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 "$r/verify_browser_workbench.py" --run course-cube-repro --fixtures "$b/spatial-workbench/certified-browser-fixtures-v1" --browser-executable $edge --playwright-module $playwright --require-fixed-cube --monochrome-reference
~~~

[实现与验收计划](superpowers/plans/2026-12-06-course-cube-handoff.md)
