# 用 OpenStill 原创调色表建立全局编辑对照

固定版 OpenStill 的 77 张原创调色表校验通过。其中七张在六张已用开发照片上生成 42 张原尺寸对照，可用于测量同一种全局风格分别作用在不同照片上会改变什么。这里得到的是已知开关和配方的监督材料。普通两图自动识别、局部编辑与真实画质收益仍待验证。[实验协议](../../experimental/adaptive-reference-20261113/openstill-look-supervision-intake-protocol.md) · [逐表与逐图数值](2026-11-30-openstill-look-supervision-intake-evidence.json)

## 来源和实际处理

冻结上游提交 `4df6f9ea60f7223ccaf4c4be04390fe0350e033c`。仅使用目录和出处都核为 OpenStill 原创且标为 CC0-1.0 的条目。包的远端 Git blob 为 `62f9993c8daa7fcbc3795ed27e4306af9906bee5`，全长 18,494,456 字节，本轮通过 HTTP 206 只下载所需范围 16,632,382–18,494,455，共 1,862,074 字节。元数据四件按长度及 Git blob 核对，范围快照按 SHA-256 核对。每张表展开红、绿、蓝平面为 33³ 个 UInt16 样本，原始平面 SHA-256 与目录全部一致。其余表保留在上游。[固定目录](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/Resources/LUTs/catalog.json) · [来源与许可](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/Resources/Licenses/LUTs/PROVENANCE.md) · [作者配方](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/Resources/LUTs/originals.json) · [打包实现](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/scripts/build-lut-pack.py)

照片为 MIT 复印室、Beyond RGB 白蓝布景和 Gros 第 2 位人物，各用两个已有实拍灯档。按上游 sRGB 表在编码 RGB 数值上插值，先取整成 RGB8，再用现有映色合成施加 80% 强度并写原尺寸 PNG。输入 ICC 元数据和写回以该本机脚本的 RGB8 对照为准，测试覆盖像素数值。OpenStill 原生渲染和完整色彩管理未在此运行。色表随输入颜色变化，与画面位置无关，可作为全局对照。[上游色表应用实现](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/Sources/OpenStillCore/CubeLUT.swift) · [本机人像对照](../../outputs/adaptive-reference-20261113/openstill-look-intake-a/gros-cold/comparison.png)

## 结果

- 中性色表在 6／6 张照片上逐像素保持。暖色表的红减蓝中位变化为 +4 到 +12，冷色表为 −12 到 −6，覆盖全部六张。提亮暗部在原图最暗四分之一像素上的中位亮度增加 6.43–17.14 个码值。
- 固定的柔和 S 曲线在六张照片上都压低暗部、抬高亮部。名为 `cool-slide` 的表在这批图上反而使红减蓝中位值增加 2–16。同一配方对不同原图的效应也随底色变化，后续应以各张目标的实际开关色差量化颜色方向。
- 固定 729 点 RGB 网格测试覆盖 2,926 对调色表，任一对的平均绝对差都高于 1 RGB8。独立插值的最大归一化绝对误差为 5.56×10⁻¹⁶。这两个量度只检查数值差异和实现，真实照片上只出片了七张表。

两遍分别用时 52.09 和 52.55 秒。核对 42 张控制图、六张对照图与一份回执，49 个文件逐字节一致。独立以另一插值实现抽算 10,794 个像素，重读原尺寸输出核对 MAE、明暗方向和身份。另经 EGM 范围审查，实际结果支持将配方用作另建的全局对照。旧素材均已用于开发，局部编辑、自动推理、未见素材与真实人类自然度评价仍须各自取证。无新增训练、模型和已安装依赖。

## 复现

从固定提交保存以下文件到本机 `openstill-look-intake-source`。按照证据 JSON 中的文件指纹核对身份。

- 从 `Resources/LUTs` 保存 `catalog.json`、`originals.json`。取 `Library.lutpack` 时传入请求头 `Range: bytes=16632382-18494455`，保存为 `library.bin`。读取脚本也支持校验身份后从完整原包提取使用范围。[固定原包入口](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/Resources/LUTs/Library.lutpack)
- 从 `Resources/Licenses/LUTs` 保存 `PROVENANCE.md` 为 `provenance.md`，保存 `CC0-1.0.txt` 为 `cc0.txt`。[许可原文](https://github.com/haon-v2/OpenStill/blob/4df6f9ea60f7223ccaf4c4be04390fe0350e033c/Resources/Licenses/LUTs/CC0-1.0.txt)

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$env:PYTHONPATH = ".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel"
$env:OPENBLAS_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe experimental/adaptive-reference-20261113/probe_openstill_look_intake.py $base "$base/openstill-look-intake-source" "$base/openstill-look-intake-new"
~~~

输出目录保存所有控制图、对照板和一份完整回执。公开阶段提交只包括协议、读取和验证源码、说明及小型数值摘要。二进制表、实拍素材、成片及环境保留本机。
