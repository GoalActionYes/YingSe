# 公开同款成片补充了轻风格与真人人像的开发反例

核对了 Photonica 的四个场景及两款编辑前后状态，共 12 张公开图。**原定两款联合人像试验有 0／8 个方向通过配准准入。** 另按分开登记的日常款和山地／夜景对照做了正常工作台出片。两版及固定减半均未通过这些描述性检查。 [配对与评分协议](../../experimental/adaptive-reference-20261113/photonica-gallery-protocol.md) · [本机成片对照](../../outputs/adaptive-reference-20261113/photonica-diagnostic-a/compare.png)

## 样例从哪里来

Photonica 用四张相同的摄影作品发布了多款预设的默认渲染。此次固定轻微的 Everyday 和有意变暖的 Road Trip，以及页面可切换的编辑前状态，分别为日光人像、逆光人像、山地和混合光夜景。原始状态可能已有摄影师编辑。本轮保存的是发布展示图，而非摄影原始档。12 张 WebP 都为 960×1200 RGB，并带同一份 sRGB ICC，共 1,794,130 字节。四张照片有四个摄影来源，样式成片来自同一发布软件，按一个开发发布源保守登记。只保存本机研究图和公开来源信息。 [日常款与摄影署名](https://photonica.studio/presets/everyday/) · [旅行款与摄影署名](https://photonica.studio/presets/road-trip/) · [原始照片许可](https://www.pexels.com/license/)

两张人像的 Everyday 均通过全图和四象限结构检查，Road Trip 各有象限低于门槛。两张人像两款在附加 SIFT 检查的第 90 百分位位移为 1.59–3.58 像素，均高于 1 像素门槛。山地和夜景两款均通过两套检查，六个不同场景的错配全部拒绝。因此原八个方向保留未准入状态。单独补查覆盖八个 Everyday 方向及山地、夜景互调的两款四个组合。人像数值须结合关键点检查的限制解读。 [配准与版本摘要](2026-12-04-photonica-gallery-evidence.json)

## 代表性的实际成片

| 输入及测区 | 13 号用未套预设的参考，目标偏离原图 | 13 号用已套预设的参考，相对预期误差 | 参考开关的有效风格响应 |
| --- | ---: | ---: | ---: |
| 山地参考 → 逆光人像，Everyday 脸部 | 31.65 RGB8 | 43.68 RGB8 | 22.9% |
| 日光人像参考 → 逆光人像，Everyday 亮近中性色 | 11.85 RGB8 | 7.46 RGB8 | 70.3% |
| 夜景参考 → 日光人像，Everyday 脸部 | 17.69 RGB8 | 17.03 RGB8 | −13.5% |
| 夜景参考 → 山地，Road Trip 整图 | 20.00 RGB8 | 21.17 RGB8 | 21.5% |

误差上限沿用 3 RGB8，预期改动大于 1 RGB8 时允许的响应为 75%–125%。日常款的参考没有施加该款预设时，异场景输入也会让目标脸部或亮色物体明显偏离原状。再应用预设后，参考真正增加的有效改动有时未传到目标，夜景到日光人像的脸部变化方向甚至相反。结论限于该公开来源的补充对照，未推出新的稳定方法或通用画质结论。两张对齐的非人像和已配准的 Everyday 对照可用于后续开发诊断，正式独立集尚未使用。

## 复核与接续

正反两遍各 44 张正常参考成片、8 张同图成片。同图保持逐像素一致。共 78 个固定命名的输入、输出、测区、对照板和回执逐字节一致，另从保存成片独立复算 90 条区域记录。4 项既有工作台评分测试通过。首轮常规导出均成功，评分因缺少本机 MediaPipe 搜索路径而中止。补上路径后直接验证已保存输入、导出回执和成片并继续评分，两遍评分各 25.24 秒。这个耗时只含恢复后的评分和绘图环节。

在 `outputs/adaptive-reference-20261113/photonica-gallery-source-v1` 准备冻结的 12 张 WebP 和 `originals.json`，各文件和公开前图的地址以原本机回执为准。使用[现有工作台环境](2026-12-04-real-reference-regression.md#怎么复现)，在 `PYTHONPATH` 中追加本机工作区捆绑的 `pypdf` 库目录和 `experimental/skin-protection-20261019/runtime/Lib/site-packages`。后者提供既有离线肤色测量依赖。选择新目录，使用相同记录复跑。

~~~powershell
$base='outputs/adaptive-reference-20261113'
$source="$base/photonica-gallery-source-v1"
$driver='experimental/adaptive-reference-20261113/probe_photonica_gallery.py'
$py='.tools/adaptive-env/Scripts/python.exe'
& $py $driver $source "$base/photonica-gallery-repro"
& $py $driver $source "$base/photonica-diagnostic-repro-a" --diagnostic
& $py $driver $source "$base/photonica-diagnostic-repro-b" --diagnostic --reverse
~~~

若常规导出已成功而测量中止，可对原目录添加 `--score-only`。评分会复核输入、准入结果和导出回执。图片、区域标注、完整回执和研究环境留本机。
