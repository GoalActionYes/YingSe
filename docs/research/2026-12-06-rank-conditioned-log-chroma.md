# 按明暗层取色仍未改善真实参考调色

上一轮的普通双图曲线改善了两组作者明暗。这次保留那条曲线，只比较全图取色与按目标、参考各自的明暗层取色。合成对照能辨别暗处暖、亮处冷与暗处冷、亮处暖。全图取色的两个输出相同，分层输出平均相差 12.37 RGB8。真实成片中，四组作者编辑和两组换灯负例仍全部未达到完整门槛。 [事前协议](../../experimental/adaptive-reference-20261113/rank-conditioned-log-chroma-protocol.md) · [本机前后成片](../../outputs/adaptive-reference-20261113/rank-conditioned-log-chroma-20261206-a/compare.png)

| 开发案例与测区 | 13 号 | 冻结明暗与旧色度 | 冻结明暗与全图取色 | 冻结明暗与分层取色 |
| --- | ---: | ---: | ---: | ---: |
| Gold 200 室内，未编辑参考右脸颊误差 | 1.96 | 5.51 | 6.41 | 7.25 |
| Gold 200 室外，未编辑参考右脸颊误差 | 1.63 | 3.10 | 2.55 | 3.89 |
| REPID 0804，有意暖调脸部误差 | 8.90 | 21.00 | 20.91 | 20.91 |
| REPID 1831，有意调色脸部误差 | 8.54 | 11.74 | 13.12 | 13.38 |
| 复印室换灯，开启态整图误差 | 28.87 | 15.90 | 16.10 | 16.03 |
| 客厅换灯，开启态整图误差 | 11.48 | 7.30 | 7.22 | 7.14 |

表内误差为平均绝对 RGB8 码值。换灯两组整图误差下降的主要收益已在冻结明暗与旧色度臂出现。相对全图取色，分层只带来小幅整图变化，同时让室内和室外两组未编辑参考的右脸颊更偏。分层共丢失 13 号原先通过的 4 项脸颊检查，全部发生在未编辑参考。REPID 0804 的全图成片误差由 15.20 降到 11.12，脸部误差却增至 20.91，不能用全图平均改善替代脸部结果。 [各状态读数与文件身份](2026-12-06-rank-conditioned-log-chroma-evidence.json)

## 复核和去留

正序 24.89 秒，反序 24.69 秒。两次的 24 张成片与一张对照图逐字节一致，两份 JSON 的内容分别一致。另用独立的 sRGB 解码计算从落盘 PNG 复核亮度，候选相对冻结图的单张平均亮度差最大为 0.1872 RGB8，单像素最大为 0.5792 RGB8。两种取色的同图检查逐像素保持。4 项既有评分工作台测试通过。作者目标与测区只用于落盘后评分，未使用独立评估素材。

结束固定明暗分层取色。当前证据说明同一亮度排名里的颜色仍取自不同内容，分层虽能表达相互关联的亮度和颜色，对这批实际参考并未提供稳定的作者编辑方向。继续研究时，先确定来源能否生成旧成片没有的色彩方向，再考虑区域保色。即便允许逐像素选择最佳减弱量，已有四组真实选择性调色仍无法联合过线。可控保色只适合单独检验已有风格迁移有效的场景。 [逐像素减弱上界](2026-12-05-equalizer-attenuation-envelope.md)

## 本机复现

先完成[上一轮全图明暗对照](2026-12-06-chromaticity-tone-consensus.md#复验)，并保留对应冻结成片和原报告身份。沿用同一研究环境与路径。在仓库根目录执行，改用两个不存在的输出目录。

~~~powershell
$base = 'outputs/adaptive-reference-20261113'
$research = 'experimental/adaptive-reference-20261113'
$py = '.tools/adaptive-env/Scripts/python.exe'
& $py -X utf8 "$research/probe_rank_conditioned_log_chroma.py" $base "$base/rank-conditioned-log-chroma-repro-a"
& $py -X utf8 "$research/probe_rank_conditioned_log_chroma.py" $base "$base/rank-conditioned-log-chroma-repro-b" --reverse
& $py -X utf8 -m unittest discover -s $research -p 'test_warmth_development_workbench.py'
~~~

本阶段是开发验证。现有产品和正式图片、真人及视频验收口径沿用原目标。
