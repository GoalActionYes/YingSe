# 映色 sRGB CUBE 在 darktable 的导入实测

映色课程候选的 sRGB CUBE 在 Windows darktable 5.6.2 的原生 LUT 3D 模块中可直接载入。用同一视频的三张 sRGB 帧核对时，旁路与原帧逐像素一致，应用色表后与映色的编码前画面最大差 1 个 8 位码值。实际调色的平均改动约 15.15 个码值，明显大于读回差异。此试验验证普通全局色表的静帧交接。 [课程候选说明](https://github.com/GoalActionYes/YingSe/blob/1f21f3480ccc16ced4034b46f9dae7e1f23ff76d/docs/OLD13_COURSE_CUBE_HANDOFF.md) · [darktable LUT 3D 手册](https://docs.darktable.org/usermanual/5.6/en/module-reference/processing-modules/lut-3d/)

| 原视频帧 | 旁路平均绝对差 | 应用平均绝对差 | 应用 P99／最大差 |
| --- | ---: | ---: | ---: |
| 0 | 0 | 0.001234 | 0／1 |
| 25 | 0 | 0.001209 | 0／1 |
| 74 | 0 | 0.001186 | 0／1 |

选择既有交接包中的 0、1.00、2.96 秒，保持 640 × 360、sRGB 和完整 LUT 强度。课程 CUBE 已烘焙映色的 10% 参考强度和亮度 +18。三张原帧各做模块关闭和开启两个状态。事前门槛为平均绝对差 ≤ 0.5、P99 ≤ 1、最大通道差 ≤ 4，且开启产生实际颜色变化。CLI 日志确认软件在开启时执行四面体 LUT 3D，关闭时未执行该节点。两次交换素材与状态的运行顺序，导出 RGB 像素相同。首轮使用 Windows 反斜线路径，导出器未落盘，改为正斜杠路径。脚本初版把加载文件与运行节点等同，随后核查日志发现关闭模块时也可能预载。PNG 文件还会写入变化的 EXIF 文本及 ICC 日期，因此复验使用实际 RGB 像素。 [数值、文件身份和图像像素哈希](2026-12-07-darktable-course-cube-evidence.json)

## 正常使用

1. 在映色课程版对通过同画面校验的固定调色选择 sRGB CUBE。将文件放入 darktable 的 LUT 根目录。
2. 在 darktable 打开原始 sRGB 图像，启用 LUT 3D，选择该 CUBE，应用色彩空间选 sRGB、插值选四面体。使用模块开关检查前后效果，确认后继续调整或导出。
3. 含主体与背景分别处理的效果使用映色的 ProRes MOV 交接，保留已渲染效果。Premiere 和达芬奇的原生视频导入与剪映等自动匹配对照仍待实测。 [视频交接包与验证范围](2026-12-06-nle-rec709-full-clip.md)

## 本机复现

在项目根执行。材料和完整导出留在本机的 outputs 目录。脚本读取已有课程交接包，并用隔离配置打开 darktable。将输出参数设为尚不存在的目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$driver = 'experimental/adaptive-reference-20261113/probe_darktable_course_cube.py'
& '.tools/adaptive-env/Scripts/python.exe' -X utf8 $driver "$base/course-rec709-nle-import-final-a" 'E:/darktable/bin/darktable-cli.exe' "$base/course-darktable-handoff-repro"
~~~
