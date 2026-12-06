# 同画面 CUBE 导出候选

本候选在 13 号课程界面增加同画面固定调色的 CUBE 导出。导入图片或视频及该画面的调色稿。视频定位到样帧对应时刻后，点击「应用此帧」。同画面校验通过时，导出格式出现「.cube · 同画面调色」。导出的 64³ 色表包含当前强度及基础、HSL、曲线微调。自动路径仍沿用 13 号。 [同画面校验的来历](research/2026-11-15-certified-aligned.md) · [原型对照](https://github.com/GoalActionYes/YingSe/blob/a537c854940782f016fef2acbe60d5b4137c9aea/docs/research/2026-12-06-nle-grade-handoff.md)

从本工作树双击 [15-打开映色课程版.cmd](../00-从这里开始/15-打开映色课程版.cmd)。首次需要已有本机 Python、FFmpeg 与第 13 号固定权重。项目保存在本工作树的独立本机目录。剪辑应用中需要原色时，请直接使用原片。空间调色和纯黑白专用路径继续用图片或视频交付。关闭克隆且保留手动调整时，已验证的同画面路径仍可导出当前调整。

## 选择色表编码

选中 CUBE 后，使用「色表编码」选择 LUT 实际接收和输出的 RGB。两种编码都包含当前强度和微调。旧工程里没有编码记录时使用 sRGB。新选项保存在工程、任务报告和下载文件名里。

| 处理位置的输入和输出 | 选择 |
| --- | --- |
| SDR sRGB | sRGB |
| 显示参考 SDR、Rec.709 原色、Gamma 2.4 | Rec.709 Gamma 2.4 |

新表的定义为纯 2.4 幂、黑位为零、RGB 值归一化至 0–1。使用广色域或 Log 工作空间时，先按剪辑项目设置把 LUT 的输入转换到选定域，把结果转换回工作空间。仅改变监看伽马无法确定 LUT 接收的数据。已有空间效果也可通过剪辑用 [ProRes MOV](OLD13_COURSE_EDITING_MOV.md) 交接。[ITU 显示传递函数参考](https://www.itu.int/rec/R-REC-BT.1886/en)

## 结果

| 读回路径 | 照片，50% 强度和亮度微调 | 短片选择的第 1 秒参考帧 |
| --- | ---: | ---: |
| FFmpeg 32 位浮点 RGB，最后按映色规则取整 | 平均 0.0004 RGB8，最大 1 | 平均 0.0012 RGB8，最大 1 |
| FFmpeg 直接 8 位 RGB | 平均 0.9927 RGB8，最大 1 | 平均 0.2699 RGB8，最大 1 |

两种插值各自得到表内读数。首次浏览器测试已完成下载，但照片的直接 8 位重放未达到原定平均误差 0.5 的要求。保持导出的 CUBE 不变，用 OpenColorIO 和直接输入归一化浮点 RGB 的 FFmpeg 复测，读数一致，方法能够区分查表计算与额外精度转换的误差。原 8 位反例留在复验记录。两遍新的浏览器运行均能从照片和选定视频帧导出，恢复照片 CUBE 的格式、强度和亮度，换成普通参考后隐藏 CUBE，并复测 0% 原色旁路、撤销和已有 PNG／有声 MP4。两遍的 CUBE 逐字节一致。以相同设置复测上一版，候选的 PNG 和有声 MP4 分别和基线逐字节一致。通过 21 项空间与导出测试和 92 项常规参考调色回归。启动器的启动、复用和停止检查通过。 [复验数据](research/2026-12-06-course-cube-handoff-evidence.json)

这是同画面功能的候选，适合进一步做真实剪辑导入。Premiere 和达芬奇读取、色彩管理和两款软件默认匹配的对照尚未实测。空间调色的跨场景画质继续按正式门槛验收。

### Gamma 2.4 编码回归

两遍从独立浏览器工程下载照片和第 1 秒样帧的 Rec.709 Gamma 2.4 色表。将原像素转换到该域后，分别用 FFmpeg 三线性和四面体查表，再转回 sRGB 与映色的直接渲染比较。两种插值读数一致。照片的平均误差为 0.00318 RGB8，视频样帧为 0.00204。两个样例的 P99 为 0、最大差为 1。OpenColorIO 2.5.2 使用两种编码的色表复核，转回共同的 sRGB 后最大差同为 1。读数覆盖两份同画面样例及其实际手动调整。

两遍的七份下载逐字节相同。原有两份 sRGB CUBE、PNG、有声 MP4 和 25 fps ProRes MOV 与上一候选逐字节一致。本次验证了色表编码选择、下载名、报告、项目重启恢复、零强度旁路以及异景参考隐藏色表。20 项空间与导出相关测试、92 项普通参考调色回归通过。[复验读数和文件哈希](research/2026-12-06-course-rec709-cube-evidence.json)

## 回退与复验

只回退 Gamma 2.4 选项时，打开 `aed5628` 的独立副本，并在剪辑软件中按 sRGB 色表或 ProRes MOV 使用。回退整组交接功能时，打开 `81fc153` 的原课程版入口。候选的 CUBE 和验证成片只存在于本机验证目录。已有项目可按原方式恢复。若把候选工程交给旧版继续编辑，选择旧版支持的 PNG 或 MP4 导出。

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
