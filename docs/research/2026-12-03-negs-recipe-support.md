# 人像胶片重放的曝光条件与色表适用范围

上一轮将手动滑杆固定在 0 EV。检查回执和 Negs 的实现后确认，RAW 仍开启「匹配相机亮度」。它以相机预览为基准，会随胶片或相纸重新求曝光。普通 sRGB 色块则走自动测光。这两个步骤均未烘入 Negs 原生 CUBE。此次分开控制曝光，并使用完全相同的三张实拍 DNG、同一批测区和实际出片进行验证。 [事前协议和曝光补记](../../experimental/adaptive-reference-20261113/negs-recipe-support-protocol.md) · [Negs 曝光实现](https://github.com/noahhaasis/negs/blob/main/web/app.js)

## 色表能重现固定曝光的色块

用 512 个固定 sRGB 色块比对两种胶片的原工具 JPEG 与 33³ CUBE。两种曝光条件下，分别导出的 Portra 400 和 Ektar 100 色表哈希相同。JPEG 统一转 sRGB，取色块内区的通道中位数，与原生色表用 OpenColorIO 渲染的结果比较。

| 配方 | 自动测光下 MAE／第 95 分位误差 | 关闭自动测光后 MAE／第 95 分位误差 |
| --- | ---: | ---: |
| Portra 400 | 32.51／45 | 0.43／1 |
| Ektar 100 | 32.79／48 | 0.45／1 |

单位为 RGB8。关闭后，两份表都达到事前的 MAE ≤1、95 分位 ≤2。原生 CUBE 的有效范围覆盖固定 sRGB 输入和这组打印设置。在 RAW 上还需自己解决解码、白平衡、曝光和打印之前的颜色域。普通 CUBE 也无法保存随位置和邻域变化的效果。 [Negs 色表说明](https://github.com/noahhaasis/negs#export) · [数值与身份](2026-12-03-negs-recipe-support-evidence.json)

## 实图重放

三份 RAW 各在原亮度匹配与固定 0 EV 条件下重新生成基准和风格成片。关闭「匹配相机亮度」后还需关闭普通自动测光，才能留在手动曝光。记录了六份 JPEG 的控制状态。除这两个曝光选项外，成片对应的其他登记设置相同。对照看的是各曝光条件自身的预期成片。三张图使用上一轮冻结的整图、脸部和浅色区蒙版。

原亮度匹配下，三次映射完整通过 0／3。固定曝光后，用同条件的参考前后图和同一个三次方法，完整通过 1／3。上一轮眼镜人像浅色区的误差／响应为 3.59／278%，固定曝光条件下为 0.55／90%。两个条件的预期成片不同。这里测的是曝光策略对同款重放难度的影响，不能视作自动修复了旧成片。

固定曝光下，用相同的 8 近邻算子分别拿单张参考样本与外部配方色样做实际对照。配方端是 35,937 个共同输入色的两份输出。量化去重后有 34,645 个 Portra 输入颜色。两臂只改变配对样本来源，不把目标图的预期成片交给拟合。它们都沿用 80% 强度。

| 目标 | 脸部误差／风格幅度，参考样本 → 配方样本 | 浅色区误差／风格幅度，参考样本 → 配方样本 |
| --- | ---: | ---: |
| 红背景人像 | 0.50／76% → 0.52／76% | 0.74／96% → 0.78／97% |
| 牛仔服人像 | 0.81／72% → 0.48／89% | 0.93／49% → 0.53／83% |
| 眼镜人像 | 0.51／93% → 0.45／89% | 0.70／77% → 0.53／92% |

配方样本逐方向过 2／3。红背景目标的整图预期变化仅 0.88 RGB8，未达到 1 RGB8 的可测要求。眼镜人像浅色区相对同算子对照只降低 0.16 RGB8，低于事前的 0.50，因此整轮未晋级。牛仔服的改善发生在最近色样距离反而增加的情况下，脸部距离中位数为 1.73 → 3.61，浅色区为 2.24 → 3.74 RGB8。结果支持正确的颜色变化信息具有价值。实际色样和配方色样的颜色分布与响应来源都不同，不能把增益独立归因于距离或样本数量。 [本机实际出片](../../outputs/adaptive-reference-20261113/negs-recipe-support-confirmed-a/comparison.png)

## 验证与复现

两种色块条件、真人固定曝光条件分别反序导出。各组内部全部 JPEG 和 CUBE 按哈希一致。两遍映色固定曝光输出各约 54 秒，36 份 PNG 与数值报告一致。两遍近邻比较的 9 份文件逐件一致，独立重读结果复算 18 项测区误差及可测投影。EGM 复核后对曝光和源文件增加校验。故意传入旧的亮度匹配照片时，程序在出片前拒绝。浅色区缺测或无可评分投影时会记录为未通过。冻结测区逐件匹配上轮，目标 80% 混合复算逐像素一致。工作台 4 项已有测试通过。阶段保留胶片、曝光和渲染的开发控制，本轮未训练、未接入产品或使用封存素材。

下列命令使用前一轮的 DNG、浏览器环境和冻结测区。每个输出目录须为新目录。外部配方与真人成片均留本机。

~~~powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$src = "$b/negs-same-exposure-source"
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$env:PYTHONPATH = ".;$e;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:NO_PROXY = '127.0.0.1,localhost'
$env:OPENBLAS_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
$browser = "$src/playwright-runtime/package/index.js"
& $py "$e/probe_negs_recipe_support.py" "$b/negs-chart-check" --prepare-chart
node "$e/export_negs_same_exposure.cjs" "$b/negs-chart-check" "$b/negs-auto-check" $browser $edge --chart
node "$e/export_negs_same_exposure.cjs" "$b/negs-chart-check" "$b/negs-manual-check" $browser $edge --chart --manual-exposure
node "$e/export_negs_same_exposure.cjs" $src "$b/negs-portrait-manual-check" $browser $edge --manual-exposure
& $py "$e/probe_negs_same_exposure.py" "$b/negs-portrait-manual-check" "$b/negs-portrait-score-check" --zones-from "$b/negs-same-exposure-verified-a"
& $py "$e/probe_negs_recipe_support.py" "$b/negs-recipe-check" --chart "$b/negs-chart-check/chart.png" --auto "$b/negs-auto-check" --manual "$b/negs-manual-check" --photos "$b/negs-portrait-score-check" --portrait-exports "$b/negs-portrait-manual-check" --baseline-exports "$b/negs-same-exposure-render-isolated" --frozen-zones "$b/negs-same-exposure-verified-a"
~~~
