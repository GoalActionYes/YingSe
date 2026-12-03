# 同一创作者胶片配方在两张实拍人像上的调色对照

取室内与室外两张不同摄影者的 RAW，使用社区创作者 Bazdesh 发布的 Gold 200 配方。正常双图下，1.3 和 13 号均为 0／4 完整通过，减半通过一个无编辑参考，两个有意编辑都失败。给到参考编辑前后图时，离线颜色重放在两个方向都通过。例如从室内借调到室外，13 号右脸颊误差为 **25.10 RGB8**，有参考前后图的重放降到 **2.09 RGB8**。该对照补齐了不同摄影者、不同场景、已知同款编辑的实图例子。 [事前协议](../../experimental/adaptive-reference-20261113/pixls-creator-gold200-protocol.md) · [本机同框对照](../../outputs/adaptive-reference-20261113/pixls-creator-gold200-run-a/compare.png)

## 原件与配方怎么控制

两张分别由 pu.photograph 和 Fenny 在 PIXLS.US 发布，共取两份 RAW 和一份小型预设归档，合计 54,696,678 字节。两张 RAW 依照发布说明保留署名和非商业研发范围。配方属于创作者公开分享的社区预设。原件、完整配方和生成图留本地。两位摄影者的发表成片未用于评分。 [室内发布](https://discuss.pixls.us/t/home-portrait-give-me-your-version/54329) · [室外发布](https://discuss.pixls.us/t/portrait-at-a-live-statue-fair/61227) · [配方发布](https://discuss.pixls.us/t/spektrafilm-presets-share-thread-darktable-styles/59686) · [社区许可](https://discuss.pixls.us/tos)

前态由 Negs 默认 Gold 200 与 Ultra Endura 渲染。后态用 Negs 原生导入作者配方，两态都用作者预设的日光相机白平衡，保留配方自身的测光和颗粒。两态均关闭额外的「匹配相机亮度」。导入回执核对胶卷、相纸、放大机光源、滤色、预闪、胶片底色、扫描校正和光谱方法。原始 JSON 的预闪中性滤色字段不由 Python 原工具的预设映射读取，Negs 也为它保留渲染器自己的设置。这里的参照是同一个 Negs 渲染器里默认配方与创作者配方的实际差异。浏览器采用本地 CPU 渲染，拦截非同源及非只读请求。 [Negs 实现和隐私](https://getnegs.com/try/credits) · [Python 配方映射](https://github.com/andreavolpato/spektrafilm/blob/experimental/src/spektrafilm_gui/params_mapper.py)

两个前后配对的梯度余弦分别为 0.9763 和 0.9579，均进入出片。目标预期对本机显影前后按软件 80% 混合。两版映色推理使用目标前态和当前参考，先写出回执，再读取目标后态作离线评分。评分保留双颊、浅墙／浅衣物、近中性色和整图。 [登记测区](../../experimental/adaptive-reference-20261113/pixls-creator-gold200-regions.json)

## 同一对输入的成片结果

| 目标 ← 参考 | 测区 | 1.3 | 13 号 | 固定减半 | 已知参考前后 |
| --- | --- | ---: | ---: | ---: | ---: |
| 室内 ← 室外 | 整图 | 10.38 | 11.81 | 15.21 | 1.09 |
| 室内 ← 室外 | 浅墙 | 6.42 | 18.08 | 21.09 | 1.61 |
| 室外 ← 室内 | 整图 | 10.76 | 12.61 | 14.86 | 1.61 |
| 室外 ← 室内 | 右脸颊 | 14.10 | 25.10 | 28.77 | 2.09 |

误差为相对目标 80% 预期成片的 RGB8 MAE。浅墙在普通 13 号里只得到约 23% 的预期幅度，右脸颊约 22%。作者预设对室内暗脸和室外亮脸的颜色作用并不同，减半在两个方向均进一步漏调。13 号用未开启作者配方的普通参考时，也分别使登记浅墙和浅衣物偏 6.08 和 4.83 RGB8。已知参考前后的对照额外使用一张参考原图，两个有意编辑的留块误差为 1.37 和 0.89，两个关闭态直接保持原图。 [独立复算摘要](2026-12-03-pixls-creator-gold200-evidence.json)

本批补上了同一创作者配方在不同拍摄来源间的两种已知编辑诊断。素材已经用于开发，且只覆盖一款作者配方。后续可以用这里与 Gros 的受控灯光分别验证是否保住真实用色和目标受光。可迁移的颜色变化已有更多证据，普通双图仍缺可靠的自动估计和可晋级的彩色候选。 [独立评价和视频门槛](2026-12-03-portrait-delivery-handoff.md)

## 复现

按本机输出目录的起止时间计，两遍显影和导出约 86 秒，两遍映色出片及评分分别约 64 秒和 74 秒。两遍四张显影图及 21 张评估范围内的成片和对照图逐个同哈希，解析后的评分一致。独立从实际 PNG 复算 60 项登记测区误差和可测投影，并核对两版共四张同图成片。浏览器测试最先在引擎未就绪时打开照片，最终以 CPU 后端明确等待就绪。

按数值摘要中的 URL、长度、ETag 和 SHA-256 取件，分别存作 `Presets.zip`、`home.ARW` 和 `statue.NEF`。归档成员 `04 GOLD200_billydeeinsp.json` 单独保存为 `creator-gold200.json`，校验哈希。源码目录外保持本机 `sources.json`，其数组就是数值摘要的 `sources` 字段。复用已有 Edge 和 Playwright 环境，以及 1.3、13 号及模型依赖。每次使用新输出目录。 [前序运行环境](2026-12-03-gros-capture-opposed-grades.md)

```powershell
$b = 'outputs/adaptive-reference-20261113'
$e = 'experimental/adaptive-reference-20261113'
$env:PYTHONPATH = ".;$e;.tools/tf-convert-env/Lib/site-packages;$b/scipy-capacity-20261122/wheel;$b/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$b/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS = '2'
$env:OMP_NUM_THREADS = '2'
$py = './.tools/adaptive-env/Scripts/python.exe'
$edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
$playwright = "$b/negs-same-exposure-source/playwright-runtime/package/index.js"
node "$e/export_pixls_creator_gold200.cjs" "$b/pixls-creator-gold200-source-a" "$b/pixls-creator-gold200-render-new" $playwright $edge
& $py "$e/probe_pixls_creator_gold200.py" prepare "$b/pixls-creator-gold200-render-new" "$b/pixls-creator-gold200-prepared-new"
& $py "$e/probe_pixls_creator_gold200.py" run "$b/pixls-creator-gold200-prepared-new" "$b/pixls-creator-gold200-run-new-a"
& $py "$e/probe_pixls_creator_gold200.py" run "$b/pixls-creator-gold200-prepared-new" "$b/pixls-creator-gold200-run-new-b" --repeat b
```
