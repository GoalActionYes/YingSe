# 实拍灯光与后期冷暖对调色的影响

冻结 Gros 第 2、3、4 包各一位人物。每人有两种实际拍摄灯光，每张 JPEG 再分别用同一软件解码为关闭编辑、暖调、冷调。两版映色在普通双图下均为 **0／36** 完整通过，固定减半也是 **0／36**。另给参考图编辑前后的离线重放，在 24 个有意编辑案例里通过 19 个。该差距支持继续验证两张普通输入里有没有可靠的编辑线索，也保留了五个重放仍欠幅度的反例。 [事前协议](../../experimental/adaptive-reference-20261113/gros-capture-opposed-grades-protocol.md) · [本机全量对照](../../outputs/adaptive-reference-20261113/gros-capture-opposed-run-a/compare.png)

## 材料和适用范围

六份原件有公开许可，固定哈希和路径沿用先前取用记录。第 2、4 包两档快门相同，第 3 包从 1/50 秒换到 1/60 秒。两档来自有实际拍摄条件变化的灯光，不能从 EXIF 白平衡模式推断具体增益，也不能把差异只归给色温。RAWmakase v0.10.0 对作者发布的 JPEG 使用固定 Warm、Cool 预设，输出 sRGB PNG，尺寸为 1024 × 683。关闭态经同一流程。 [数据来源及许可](2026-11-22-gros-remaining-archives.md) · [原件哈希清单](../../experimental/adaptive-reference-20261113/gros-capture-opposed-grades-sources.json)

同一 JPEG 的 12 对编辑前后图都通过配准，三组不同灯光的实拍原图都未达到逐像素配准条件。跨灯只比较各幅上预先登记的同部位区域均值。六种实拍状态的 12 处脸颊均有方向相反、幅度可测的后期反应。白幕 4／6 达到相同条件，第 3 包两档白幕不能据此判断后期冷暖的两个方向。所有数值均保留。 [测区](../../experimental/adaptive-reference-20261113/gros-capture-opposed-grades-regions.json)

## 普通双图的实际导出

两版各做 36 张普通 PNG、6 张同图检查，80% 强度，手动项使用默认值。12 张同图成片逐像素保持。每个目标读取另一人分别开关冷暖的参考。离线目标由该目标自身的同预设成片按 80% 混合而成。该预期在两版正常导出回执写出后才用于评分。

| 案例与测区 | 13 号未编辑参考的平均偏差 | 13 号额外暖调响应 | 13 号额外冷调响应 |
| --- | ---: | ---: | ---: |
| 第 2 包暖灯 ← 第 3 包暖灯，白幕 | 28.29 RGB8 | 27.3% | 44.1% |
| 第 3 包暖灯 ← 第 4 包冷灯，右脸颊 | 26.76 RGB8 | 115.9% | 36.0% |

响应按相对未编辑参考成片的增量计算。后一个案例确实保住了暖调增量，参考原色误传和冷调不足仍同时存在。固定减半后两处偏差分别为 14.51 和 13.38 RGB8，仍超过 3，冷调增量又分别降到 15.0% 和 16.2%。13 号的 54 项跨目标灯光、分区残余差均超过 3 RGB8，固定减半后仍有 41 项超过。实际换灯后，算法保住目标原有受光这一项也待解决。 [单组实图](../../outputs/adaptive-reference-20261113/gros-capture-opposed-run-a/screen-example-local.png) · [全部原始评分](../../outputs/adaptive-reference-20261113/gros-capture-opposed-run-a/results.json) · [复算摘要](2026-12-03-gros-capture-opposed-grades-evidence.json)

## 已知参考编辑前后的诊断

仅给已有三次颜色拟合代码同一参考的前后图，24 次编辑重放均先通过参考图片的留块误差门槛。重放到另一人的原图后，暖调有 10／12 完整通过，冷调有 9／12，12 次无编辑都保持原图。第 3 包暖灯目标参考第 4 包冷灯时，右脸颊暖调和冷调的投影分别只有 59.3% 和 62.3%，均低于 75% 门槛。这个反例表明，从参考抽出变化后，部分素材仍存在跨人物应用幅度的问题。诊断多读一张参考原图，未编辑对照直接保留原图，两项都和普通双图成绩分别记录。 [重放实现](../../experimental/adaptive-reference-20261113/probe_commons_authored_portrait_replay.py)

本批补齐了已有实拍人像中的相反后期控制，可以用来同时淘汰误染、漏调和一律保色的候选。三人都已用于开发且来自同一发布。日后若出现来自正常两图的新线索，先用这里和室内白墙的成片比对，复用相同的准入门槛。后续开发还需要加入真正的跨场景作者编辑和独立来源。 [既有墙面对照](2026-12-03-mit-raw-crossed-opposed.md) · [完整产品画质和交付门槛](2026-12-03-portrait-delivery-handoff.md)

## 复现

正序和反序显影分别为 39.48 秒和 43.77 秒，工作台导出加离线重放和评分分别为 245.36 秒和 222.83 秒。两遍共用相同程序和参数，18 张显影图、157 张成片与对照图的哈希逐件相同，解析后的评分一致。另从落盘 PNG 独立复算 324 项脸颊和白幕误差、162 项换灯残差及 12 张同图一致性。这里的时间覆盖本轮静态图片实验。

保留发布 JPEG 和预设在本地，按清单路径加载。运行前准备已有的 1.3 导出环境、13 号模型和 RAWmakase v0.10.0。复验使用新目录，在两条命令后分别追加 `--reverse`。 [前序共用环境](2026-12-03-mit-raw-crossed-opposed.md)

```powershell
$base='outputs/adaptive-reference-20261113'
$env:PYTHONPATH=".;experimental/adaptive-reference-20261113;.tools/tf-convert-env/Lib/site-packages;$base/scipy-capacity-20261122/wheel;$base/colour-tools-20261122/colour_science-0.4.7-py3-none-any.whl;$base/sparks-aces-ocio-2.5.2/wheel;experimental/skin-protection-20261019/runtime/Lib/site-packages"
$env:OPENBLAS_NUM_THREADS='2'
$env:OMP_NUM_THREADS='2'
$python='./.tools/adaptive-env/Scripts/python.exe'
$script='experimental/adaptive-reference-20261113/probe_gros_capture_opposed_grades.py'
$renderer=Get-ChildItem -LiteralPath "$base/rawmakase-0.10.0-research-runtime/portable" -Recurse -File -Filter rawmakase.exe | Select-Object -First 1 -ExpandProperty FullName
& $python $script prepare $base $renderer "$base/gros-capture-opposed-prepare-new"
& $python $script run "$base/gros-capture-opposed-prepare-new" "$base/gros-capture-opposed-run-new"
```
