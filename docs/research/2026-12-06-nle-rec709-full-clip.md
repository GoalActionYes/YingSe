# 在 Premiere 和达芬奇检验映色的剪辑文件

从本机 [交接测试目录](../../outputs/adaptive-reference-20261113/course-rec709-nle-import-final-a/) 取原片、两份映色导出的色表、三张基准输出帧和有声空间调色 MOV。这套素材用于核对导入及调色重放。三张基准从第 0、25、74 帧取样，时间分别为 0.00、1.00、2.96 秒。 [课程候选版本](https://github.com/GoalActionYes/YingSe/tree/1f21f3480ccc16ced4034b46f9dae7e1f23ff76d)

## 导入说明

1. 创建 25 fps SDR 时间线，导入 `input-audio.mp4`。先不加 LUT，确认能看到 75 帧和有声音的原镜头。导出三个位置的无损静帧。转换到共同的 sRGB 后，与同编号的 `frame-…-original.png` 核对。样片的 H.264 流没有报告颜色标签，映色的普通 SDR 解码 RGB8 是本次参照。若旁路读取已有偏差，先核对剪辑软件对源片的色彩解释、输出转换与数据电平。
2. 将 `browser-video-gamma24.cube` 加在接收和输出 Rec.709 原色、Gamma 2.4 的处理节点上。若节点实际接收和输出 sRGB，改用 `browser-video.cube`。保持效果强度为全量，文件已包含映色设定的 10% 参考强度和亮度 +18。Premiere 在提供 Lumetri 的版本可通过导入 LUT 的入口选择文件。达芬奇可在色彩管理中打开 LUT 文件夹并刷新列表，再在所选节点应用。使用 Log、广色域或 HDR 的时间线时，需要围绕 LUT 节点明确设置域转换。只改监看伽马不会更改 LUT 实际接收的 RGB。 [Premiere LUT 说明](https://helpx.adobe.com/premiere/desktop/correct-color/add-color-effects/add-look-up-tables.html) · [达芬奇参考手册](https://documents.blackmagicdesign.com/UserManuals/DaVinciResolveReferenceManual.pdf)
3. 再取同位置图片，按同一种方式转换到 sRGB，与 `frame-…-expected.png` 核对。如果差异接近 `frame-…-gamma24-wrong-srgb.png`，优先检查 LUT 节点实际接收的编码。保留应用版本、输入／输出色彩设置、原片旁路和应用色表两组帧。旁路差异可帮助判断偏差是否出现在查表之前。
4. 导入 `browser-editing.mov` 到同时间线，核对 75 帧、25 fps 和声音，来回拖动检查播放。这份文件已渲染人物与背景的空间调色，应直接使用。它与固定 CUBE 是同一原片的两种不同调色案例，颜色可以不同。 [ProRes 导出范围](https://github.com/GoalActionYes/YingSe/blob/1f21f3480ccc16ced4034b46f9dae7e1f23ff76d/docs/OLD13_COURSE_EDITING_MOV.md)

## 全片复验

产品对第 1 秒的参考样张完成同画面校验。用浏览器两次实际下载的 CUBE 对每一帧查表，比较映色固定映射渲染的编码前画面。单位为 RGB8 码值，最差帧平均和 P99 分别在 75 帧各自取最大值。三线性与四面体在此片的两种正确编码内得到相同结果。

| 路径 | 最差帧平均误差 | 最差帧 P99 | 最大单通道误差 |
| --- | ---: | ---: | ---: |
| sRGB 色表作用于 sRGB | 0.00124 | 0 | 1 |
| Gamma 2.4 色表作用于 Gamma 2.4 | 0.00228 | 0 | 1 |
| Gamma 2.4 色表直接作用于 sRGB | 1.09700 | 9 | 13 |

正确设置的四个组合均通过预定全片门槛。错用设置超过全部三项门槛。OpenColorIO 另读 Gamma 2.4 表，在三张代表帧上与 FFmpeg 四面体逐像素一致。两次用不同浏览器回执并交换查表顺序，落盘的 27 个试验文件逐字节一致。复算时直接打开 PNG 比较三张代表帧，并复核原片和 ProRes 的尺寸、帧率和音轨声明。首次两遍生成 ICC 时 PNG 自动写入了不同创建时间，改用确定的 PNG sRGB 标记后重新验证。本机没有检测到 Premiere 或达芬奇的可运行入口，实际应用导入、色彩管理和原生匹配比较仍待在相应机器验证。素材都已用于开发，不能进入跨场景画质的正式独立评估。 [数值与输入哈希](2026-12-06-nle-rec709-full-clip-evidence.json) · [事前协议](../../experimental/adaptive-reference-20261113/nle-rec709-full-clip-protocol.md)

## 本机复现

沿用已有 Python、FFmpeg 和本机 OpenColorIO 2.5.2。第一次从浏览器验证 A 读取，第二次改读浏览器验证 B，换用另一个新输出目录并加 `--reverse`。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$bench = "$base/spatial-workbench"
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$env:HF_HUB_OFFLINE = '1'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$research/probe_nle_rec709_full_clip.py" "$bench/certified-browser-fixtures-v1" "$bench/course-gamma24-cube-20261206-a" "$base/course-rec709-nle-repro-a"
~~~
