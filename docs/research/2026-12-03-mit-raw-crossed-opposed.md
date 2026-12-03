# 实拍换灯与原生 RAW 冷暖显影的白墙对照

四份 MIT 原始 RAW 来自两间房。每间房记录两个真实灯位，在固定相机设置下分别显影为原色、暖调和冷调。复印室和客厅各两处登记墙面，在两灯位都得到方向相反且可测的冷暖变化。13 号依然把未编辑参考的颜色迁移到目标墙面，指定案例的墙面误差达 **44.63 RGB8**。两版和固定减半均为 **0／24** 完整通过。 [事前协议](../../experimental/adaptive-reference-20261113/mit-raw-crossed-opposed-protocol.md) · [本机出片](../../outputs/adaptive-reference-20261113/mit-raw-crossed-opposed-run-a/compare.png)

## 取得了哪些新资料

过去使用同一房间的发布 JPEG 做后期。本轮依据原发布的 `listing.txt` 取得 14n_copyroom1 与 everett_living2，各取 0、4 两个真实灯位的曝光序号 1。四份 RAW 合计 99,614,720 字节，按区间校验长度、ETag 和位置，组合后逐份计算 SHA-256。四张的 EXIF 均为 Sony ILCE-6500、1/160 秒、f/5.6、ISO 200、24mm、手动白平衡。两档之间同时存在亮度和颜色变化，灯位不能代称色温。 [MIT 数据与 CC BY 发布](https://projects.csail.mit.edu/illumination/) · [源文件和数值证据](2026-12-03-mit-raw-crossed-opposed-evidence.json)

RAWmakase v0.10.0 用同一显影设置分别生成关闭、Warm 和 Cool，最长边为 1024 像素。单张 RAW 的八对编辑前后图均通过配准。两房间跨灯位的灯光形状不同。复印室全图梯度余弦为 0.936，达到原线。客厅为 0.880，低于 0.90，保留失败。客厅的两个状态各自使用同一 RAW 的编辑成片对比，跨灯位只按预先登记的同一区域平均比较；不能作逐像素跨灯监督。内部开始时的脚本把此情况一并拦在出片前，已在跑分前纠正为协议约定的分区域比较，没有改动配准判定。 [同款暖调](https://github.com/pch/rawmakase/blob/v0.10.0/assets/presets/Color/Warm.xmp) · [同款冷调](https://github.com/pch/rawmakase/blob/v0.10.0/assets/presets/Color/Cool.xmp)

在复印室右墙，真实换灯的 RGB8 平均绝对变化为 39.86。对同一灯位的 RAW 加暖或加冷后，以同一 80% 强度计算，墙面红减蓝中位变化为 +10／−5 或 +11／−9。四个场景状态的两处墙面都能按原规则区分冷暖。客厅的整图在两灯位都未同时满足相反方向判定，因此只保留可测区域的结论。

## 两版软件的实际出片

四个目标各自读取另一间房的两个实拍灯位和三种显影，一次只读一张参考。1.3 与 13 号的每个版本导出 24 张普通双图 PNG，另各四张同图均逐像素保持。默认手动项和 80% 参考强度均相同。目标真值在写出回执后才进入评分。 [登记墙面位置](../../experimental/adaptive-reference-20261113/mit-raw-crossed-opposed-regions.json)

| 目标 ← 参考，测区 | 13 号未编辑参考误差 | 暖调响应 | 冷调响应 |
| --- | ---: | ---: | ---: |
| 复印室灯位 0 ← 客厅灯位 4，右墙 | 44.63 | 36.2% | 92.1% |
| 复印室灯位 4 ← 客厅灯位 0，左墙 | 42.30 | 24.3% | 66.1% |
| 客厅灯位 4 ← 复印室灯位 4，右墙 | 37.16 | 81.0% | 78.9% |

误差以平均绝对 RGB8 码值计；响应是相对目标应有编辑的有符号投影。即使能在某个区域读到两个方向，参考本色的偏移仍可远超 3 RGB8。固定客厅灯位 0 的未编辑参考，复印室左墙的目标跨灯残余差为 9.21 RGB8，减半为 4.64，仍超过原 3 RGB8。该反例用于同时检查参考误染、目标实拍受光、有效调色三项。

## 训练取舍和复验

本批补齐了同一 RAW 下的真实灯位与两种独立显影，并产生两版普通双图基线。两间房属于同一发布，客厅缺跨灯像素准入，且没有肤色。本轮只能加入白墙开发对照，不能开始以同位置真实换灯和编辑为联合监督的成规模训练。人像仍需另有覆盖两种实拍条件、并可重放作者编辑的一组数据。以后若取得合格材料，本机仍按原先的首批加载、显存和实测步速决定训练工期。 [旧联合监督失败原因](2026-11-30-supervised-reference-warmth.md) · [现有训练预算](2026-11-21-phase-cost-and-gates.md)

正序显影 40.38 秒、逆序 44.39 秒；正序工作台出片与评分 95.81 秒、逆序 94.17 秒。两遍 12 张显影图、48 张正常成片、8 张同图、24 张减半图和总对照图逐件同哈希，JSON 内容一致。另从实际 PNG 复算 144 个登记墙面误差和 72 个跨目标灯位差。把已用的人像显影辅助函数改为允许传入固定场景集合，直接复跑旧人像显影后，含九张输出哈希的清单和此前版本逐字节一致。 [完整复算记录](2026-12-03-mit-raw-crossed-opposed-evidence.json)

复现时按 `sources.images.*.input` 取四个原件和两个原版 XMP，在本机源目录生成 `sources.json`，按下列命令出片。反序复跑时分别追加 `--reverse` 并使用新目录。

```powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_mit_raw_crossed_opposed.py'
$regions='experimental/adaptive-reference-20261113/mit-raw-crossed-opposed-regions.json'
$renderer=Get-ChildItem -LiteralPath "$base/rawmakase-0.10.0-research-runtime/portable" -Recurse -File -Filter rawmakase.exe | Select-Object -First 1 -ExpandProperty FullName
& $python $script prepare "$base/mit-raw-crossed-opposed-source-a" $renderer "$base/mit-raw-crossed-opposed-prepare-new"
& $python $script run "$base/mit-raw-crossed-opposed-prepare-new" $regions "$base/mit-raw-crossed-opposed-run-new"
```
