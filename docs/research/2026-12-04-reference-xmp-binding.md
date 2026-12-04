# 只读参考 JPEG 的编辑记录，无法核实该重放哪一版调色

直接用两张作者发布 JPEG 做普通参考。保留全部可见像素，只去掉或替换文件内的 XMP 记录。旧 13 号对像素相同的四个改动均输出逐字节相同的 PNG。读编辑记录的离线流程，能从两张原文件选中已核验的色轮，也接受了被移到另一版本或另一张照片里的记录。停止用 JPEG 内的记录直接触发自动调色。 [事前协议](../../experimental/adaptive-reference-20261113/reference-xmp-binding-protocol.md) · [九个输入及实际出片回执](2026-12-04-reference-xmp-binding-evidence.json)

## 为什么做这组对照

已有原工具复验说明，知道参考作者实际使用的色轮时，能够在普通 sRGB 室内人像上减少误染。想把它带进软件，需要判断记录是否来自正在看的这版照片。本轮只让已核验且参数逐字节一致的两份设置进入离线色表。目标像素、强度、色表和分析入口均固定。真实换灯 JPEG、真实作者 JPEG、人工复制记录的文件分开登记。 [已知色轮的原工具结果](2026-12-04-darktable-author-wheel-portability.md) · [darktable 关于编辑历史的说明](https://docs.darktable.org/usermanual/5.6/en/overview/sidecar-files/)

## 实际导出与保真

| 输入 | 离线选中的操作 | 结果 |
| --- | --- | --- |
| 两张 Tim 原 JPEG | 各自记载的色轮 | 两种设置都识别，简化版有两处幅度不足 |
| 上述两张去 XMP | 沿用普通 13 号 | 输入像素未变，普通 PNG 未变 |
| 简化版 JPEG 加首版 XMP | 首版色轮 | 文件结构照常通过，离线成片用错色轮 |
| Gros 真实暖灯 JPEG | 沿用普通 13 号 | 缺少可用记录，现场暖光的视觉来源仍不能据此判定 |
| 同一暖灯 JPEG 加简化版 XMP | 简化版色轮 | 文件结构照常通过，整图相对同像素的原 JPEG 输出改变 30.97 RGB8 |
| 两张 Popanz 发布 JPEG | 沿用普通 13 号 | 两张都没有可重放记录，其中一张确实经过作者加暖 |

同一作者较晚版换入早版记录后，离线成片对既有原生预期的双颊平均误差达到 8.35 和 7.95 RGB8，浅色材质 4.93。正确记录下，简化版双颊均约 0.37 RGB8。即使记录正确，现有 64³ CUBE 的简化版在中性色、浅色区域只保留原生变化的 69.9%、74.3%，低于既定的 75%。两版本差分的整图幅度保留 92.7%，该项不能掩盖单一状态的不足。无新增端点超过门槛。之前原工具直接重放通过的结果仍成立，使用色表的本轮没有通过相同的完整门槛。 [色表重读与原工具参照](2026-12-04-darktable-author-wheel-cube.md)

错误拷贝是受控反例，不能推断用户照片里有多常见。单张参考的标准 XMP 既可能缺失，也可能与眼前的版本不一致。对已经确认来源的作者设置，可继续比较明确由用户选择的重放。普通双图需要单独证明能从实际可见信息区分调色与照明，并同时验收肤色、浅墙、迁移量和自然度。

## 复核

固定素材及色表采用既有回执校验。正反顺序两遍的数值都相同，九张输入、九张正常导出和九张离线结果逐文件相同。结果 JSON 的项目顺序随实验方向变化，发布摘要保留两份报告的文件哈希。原 JPEG、元数据、色表和完整成片留本机。作者图片许可与来源见原报告。 [真实作者和拍摄来源](2026-12-02-warmer-author-choice.md) · [实拍换灯来源](2026-12-03-gros-capture-opposed-grades.md)

```powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$research;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
& ./.tools/adaptive-env/Scripts/python.exe "$research/probe_reference_xmp_binding.py" $base "$base/reference-xmp-binding-repro" --reverse
```
